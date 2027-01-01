"""No fallback executor. Only an attested, disposable WSL2 process may run a program."""
from pathlib import Path
import json
import os
import subprocess
import threading

ROOT=Path(__file__).resolve().parent

class Blocked(RuntimeError):
    pass

def exchange(job):
    if job.get("op")=="author":
        if (set(job)!={"op","source","key","inputs"} or job["key"] not in ("windows","coverage","stream")
            or type(job["source"])!=str or not job["source"].isascii() or not 1<=len(job["source"])<4096):
            raise Blocked("Unsupported authored submission")
    elif job!={"op":"probe"}:
        import learner
        import workshop
        project=job.get("project")
        if project is not None:
            if project not in workshop.LEVEL or set(job)!={"project","variant","programs","inputs","op"}:
                raise Blocked("Unsupported project")
            allowed=range(3**workshop.LEVEL[project])
        else:
            allowed={code for k in learner.TOPICS if k not in workshop.LEVEL for code in learner.programs(k)}
        if (job.get("op") not in ("develop","grade") or not 1<=len(job.get("programs",[]))<=16
            or any(src not in allowed for src in job["programs"])):
            raise Blocked("Unsupported program")
        if project is not None:
            job=dict(job,programs=[workshop.generate(project,i,job["variant"]) for i in job["programs"]])
    if os.name!="nt":
        raise Blocked("Windows and Ubuntu-24.04 on WSL2 required")
    system=Path(os.environ["SystemRoot"])/"System32"
    argv=[str(system/"wsl.exe"),"-d","Ubuntu-24.04","--cd","/","--exec",
          "/usr/bin/env","-i","PATH=/usr/bin:/bin","/usr/bin/unshare","--user",
          "--map-user=65534","--map-group=65534","--keep-caps","--mount","--pid","--fork","--net",
          "--ipc","--uts","--kill-child","--propagation","private","/usr/bin/python3","-I","-S","-B",
          "-c","import sys;exec(bytes.fromhex(sys.stdin.buffer.readline().decode()))"]
    source=(ROOT/"guest.py").read_bytes()
    packet=json.dumps(job,ensure_ascii=True,allow_nan=False).encode()
    if len(packet)>900000:
        raise Blocked("Fixture size limit")
    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","USERPROFILE","LOCALAPPDATA","TEMP","TMP")}
    try:
        with subprocess.Popen(argv,cwd=system,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW) as child:
            timer=threading.Timer(35,child.kill)
            timer.daemon=True
            timer.start()
            try:
                child.stdin.write(source.hex().encode()+b"\n")
                child.stdin.flush()
                line=child.stdout.readline(4096)
                if not line.startswith(b"{"):
                    raise Blocked("WSL2 startup failed. Check Ubuntu-24.04, Python 3, unshare and libseccomp.")
                hello=json.loads(line)
                if "blocked" in hello:
                    raise Blocked("Preflight failed: "+str(hello["blocked"])[:90])
                proof=hello.get("ready",{})
                if not (proof.get("protocol")==2 and proof.get("uid")==65534 and proof.get("pid")==1
                        and proof.get("capabilities")==0 and proof.get("environment")=="WSL2"
                        and proof.get("root")=="empty tmpfs" and proof.get("filter")=="seccomp allowlist"
                        and proof.get("network")=="loopback only, socket syscalls denied"):
                    raise Blocked("Isolation evidence incomplete")
                child.stdin.write(packet+b"\n")
                child.stdin.close()
                reply=json.loads(child.stdout.readline(510000))
                if child.wait(timeout=6)!=0 or "blocked" in reply:
                    raise Blocked("Guest job refused or failed")
                if job["op"]=="probe" and reply.get("proof")!=proof:
                    raise Blocked("Inconsistent proof")
                return reply
            finally:
                timer.cancel()
                if child.poll() is None:
                    child.kill()
    except (OSError,ValueError,subprocess.TimeoutExpired) as e:
        raise Blocked("Lab unavailable or invalid response: "+type(e).__name__) from None

def probe():
    return exchange({"op":"probe"})["proof"]

if __name__=="__main__":
    print(json.dumps(probe(),indent=2))
