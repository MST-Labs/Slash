"""Guest-only bootstrap. Loaded over stdin by lab.py, never imported on the host."""
import os
import sys
import json
import ctypes as C
import errno
import socket
import sqlite3
import resource
import signal
import time

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def isolate():
    require(sys.platform=="linux" and os.uname().machine=="x86_64" and
            "microsoft-standard-wsl2" in os.uname().release.lower(), "WSL2 x86_64 required")
    require(os.getpid()==1 and os.getuid()==os.getgid()==65534,"namespace identity")
    inside,outside,count=map(int,open("/proc/self/uid_map").read().split())
    require(inside==65534 and outside>0 and count==1,"host root mapping refused")
    require([name for _,name in socket.if_nameindex()]==["lo"],"network namespace")
    require(os.path.realpath("/tmp")=="/tmp" and not os.path.islink("/tmp"),"mount point")
    libc=C.CDLL(None,use_errno=True)
    sec=C.CDLL("libseccomp.so.2")
    sec.seccomp_init.restype=C.c_void_p
    sec.seccomp_rule_add.argtypes=[C.c_void_p,C.c_uint32,C.c_int,C.c_uint]
    sec.seccomp_load.argtypes=[C.c_void_p]
    # New private mount namespace, a 4 MiB memory filesystem and no bind mounts.
    require(libc.mount(b"tmpfs",b"/tmp",b"tmpfs",14,b"size=4m,mode=0700")==0,"tmpfs unavailable")
    os.chdir("/tmp")
    os.chroot(".")
    os.chdir("/")
    require(os.listdir("/")==[] and not os.path.exists("/mnt") and not os.path.exists("/proc"),"root not empty")
    os.environ.clear()
    os.umask(0o077)
    os.mkdir("/project")
    os.chdir("/project")
    # Only the interpreter owns this preopened file. No arbitrary path operations after sealing.
    source=os.open("solution.py",os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
    modules={name:os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
             for name in ("api.py","repository.py","service.py")}
    os.closerange(3,source)
    os.closerange(max(modules.values())+1,1048576)
    require(libc.prctl(38,1,0,0,0)==0 and libc.prctl(39,0,0,0,0)==1,"no_new_privs")
    require(libc.prctl(4,0,0,0,0)==0,"dumpable")
    header=(C.c_uint32*2)(0x20080522,0)
    caps=(C.c_uint32*6)()
    require(libc.capset(header,caps)==0 and libc.capget(header,caps)==0 and not any(caps),"drop capabilities")
    for kind,limit in ((resource.RLIMIT_AS,128*1024*1024),(resource.RLIMIT_CPU,6),
                       (resource.RLIMIT_FSIZE,65536),(resource.RLIMIT_CORE,0),
                       (resource.RLIMIT_NPROC,0),(resource.RLIMIT_NOFILE,16)):
        resource.setrlimit(kind,(limit,limit))
    signal.alarm(12)
    ctx=sec.seccomp_init(0x00050000 | errno.EPERM)
    require(ctx,"seccomp init")
    allowed="read write close lseek fstat ftruncate brk mmap munmap mremap madvise clock_gettime exit exit_group rt_sigreturn rt_sigaction rt_sigprocmask getpid gettid futex".split()
    for name in allowed:
        nr=sec.seccomp_syscall_resolve_name(name.encode())
        require(nr>=0 and sec.seccomp_rule_add(ctx,0x7fff0000,nr,0)==0,"syscall allowlist")
    require(sec.seccomp_load(ctx)==0,"seccomp load")
    # Probe operations which are harmless even if the kernel filter were not active.
    for probe in (lambda:os.open("solution.py",os.O_RDONLY),lambda:socket.socket(),
                  lambda:socket.socket(socket.AF_UNIX),lambda:socket.socket(40),lambda:os.listdir("/")):
        try:
            probe()
        except OSError as exc:
            require(exc.errno==errno.EPERM,"unexpected denial")
        else:
            raise RuntimeError("isolation check failed")
    return source,modules

def write_program(fd,src,scope,name):
    raw=src.encode("ascii")
    require(0<len(raw)<4096,"source size")
    os.ftruncate(fd,0)
    os.lseek(fd,0,0)
    require(os.write(fd,raw)==len(raw),"short write")
    os.lseek(fd,0,0)
    code=os.read(fd,len(raw))
    require(code==raw,"source mismatch")

    compiled=compile(code,"/project/"+name,"exec")
    if scope is None:
        return compiled
    exec(compiled,scope)

def project_case(scope,value,table):
    db=sqlite3.connect(":memory:")
    try:
        scope["setup"](db)
        response=scope["solve"](value,db)
        # A same-connection read can include uncommitted changes. Fail those first.
        if db.in_transaction:
            return None
        rows=db.execute('SELECT event, delta FROM "' + table.replace('"','""') + '" ORDER BY event')
        return [response,[list(row) for row in rows]]
    finally:
        db.close()

# Authored synthetic exercise evaluator (guest only).
import ast

METHODS=set("get items keys values setdefault update pop append extend add discard remove sort reverse count index copy clear union intersection difference lower upper strip split join startswith endswith".split())

def authored_compile(fd,source):
    tree=ast.parse(source,"solution.py")
    require(tree.body and all(isinstance(n,ast.FunctionDef) for n in tree.body),"define functions only")
    for node in ast.walk(tree):
        require(not isinstance(node,(ast.Import,ast.ImportFrom,ast.ClassDef,ast.Global,ast.Nonlocal,
                ast.AsyncFunctionDef,ast.With,ast.AsyncWith,ast.Yield,ast.YieldFrom,ast.Await)),
                "unsupported syntax")
        if isinstance(node,ast.FunctionDef):
            require(not node.decorator_list and not node.name.startswith("_"),"plain named functions required")
        if isinstance(node,ast.Name):
            require(not node.id.startswith("_"),"private name")
        if isinstance(node,ast.Attribute):
            require(node.attr in METHODS and isinstance(node.ctx,ast.Load),"unsupported method")
    require(any(isinstance(n,ast.FunctionDef) and n.name=="solve" for n in tree.body),"missing solve")
    return write_program(fd,source,None,"solution.py")

def authored_case(code,key,value):
    builtins=(dict,list,sorted,sum,min,max,len,set,str,range,int,abs,round,tuple,enumerate,zip,
              any,all,bool,float,reversed,divmod,isinstance,map,filter)
    scope={"__builtins__":{f.__name__:f for f in builtins}}
    exec(code,scope)
    if key!="stream":
        return scope["solve"](value)
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE ledger (event TEXT PRIMARY KEY, delta INTEGER NOT NULL)")
    calls={}
    outcome=[]
    expected=0
    exhausted=False
    errors=[]
    def enforce(condition,label):
        if not condition:
            errors.append(label)
            raise ValueError(label)
    def fetch(offset):
        nonlocal expected,exhausted
        enforce(type(offset)==int and offset==expected and not outcome and not exhausted,"invalid cursor")
        calls[offset]=calls.get(offset,0)+1
        require(calls[offset]<=3,"too many attempts")
        if offset==value["fault_at"] and calls[offset]<=value["fault"]:
            exhausted=calls[offset]==3
            return {"status":503}
        end=offset+value["page"]
        expected=end if end<len(value["rows"]) else None
        return {"status":200,"events":[list(row) for row in value["rows"][offset:end]],
                "next":end if end<len(value["rows"]) else None}
    def save(event,delta):
        enforce(type(event)==str and type(delta)==int and not outcome,"invalid write")
        db.execute("INSERT OR REPLACE INTO ledger VALUES (?,?)",(event,delta))
    def finish(ok):
        enforce(type(ok)==bool and not outcome and (expected is None if ok else exhausted),"invalid finish")
        outcome.append(ok)
        if ok:
            db.commit()
        else:
            db.rollback()
    scope.update(fetch=fetch,save=save,finish=finish)
    try:
        response=scope["solve"]({})
        require(not errors and outcome==[value["fault"]<3] and not db.in_transaction,"wrong transaction result")
        return [response,[list(row) for row in db.execute("SELECT event,delta FROM ledger ORDER BY event")]]
    finally:
        db.close()

def authored_batch(fd,req):
    try:
        code=authored_compile(fd,req["source"])
    except (SyntaxError,RuntimeError,ValueError,TypeError) as e:
        return {"error":type(e).__name__,"line":getattr(e,"lineno",None),
                "detail":str(e)[:80] if isinstance(e,RuntimeError) else "check Python syntax"}
    results=[]
    for value in req["inputs"]:
        try:
            result=authored_case(code,req["key"],value)
            raw=json.dumps(result,allow_nan=False)
            require(len(raw)<24000,"output too large")
            results.append({"value":json.loads(raw)})
        except Exception as e:
            results.append({"error":type(e).__name__})
    return {"results":results}


def main():
    fd,modules=isolate()
    proof={"protocol":2,"environment":"WSL2","uid":65534,"capabilities":0,"root":"empty tmpfs",
           "network":"loopback only, socket syscalls denied","filter":"seccomp allowlist",
           "limits":"128 MiB / 6 CPU seconds / 12 wall seconds","pid":1}
    print(json.dumps({"ready":proof}),flush=True)
    # No exercise or tests enter the guest until all checks above pass.
    request=json.loads(sys.stdin.buffer.readline(1000000))
    if request["op"]=="probe":
        print(json.dumps({"proof":proof}),flush=True)
        return
    if request["op"]=="author":
        require(0<len(request["inputs"])<=40,"author input limit")
        result=json.dumps(authored_batch(fd,request),allow_nan=False)
        require(len(result)<500000,"output limit")
        print(result,flush=True)
        return
    require(request["op"] in ("develop","grade"),"unknown job")
    inputs=request["inputs"]
    require(0<len(inputs)<=64,"input limit")
    rows=[]
    for src in request["programs"]:
        scope={"__builtins__":{f.__name__:f for f in (dict,list,sorted,sum,min,max,len,set,str,range,int,abs,round)}}
        if "project" in request:
            require(set(src)==set(modules),"module inventory")
            # Compile modules in separate namespaces with explicit dependencies.
            for name,handle in modules.items():
                namespace={"__builtins__":scope["__builtins__"]}
                if name=="service.py":
                    namespace.update({k:scope[k] for k in ("fetch","save","snapshot")})
                write_program(handle,src[name],namespace,name)
                scope.update(namespace)
            fn=lambda x:project_case(scope,x,request["project"]+"_"+request["variant"])
        else:
            write_program(fd,src,scope,"solution.py")
            fn=scope["solve"]
        start=time.monotonic_ns()
        out=[]
        for value in inputs:
            try:
                out.append(fn(value))
            except (sqlite3.IntegrityError,TypeError,KeyError,IndexError,ValueError,ZeroDivisionError,AttributeError):
                out.append(None)
        rows.append({"values":out,"ns":time.monotonic_ns()-start})
    result=json.dumps({"results":rows},allow_nan=False)
    require(len(result)<500000,"output limit")
    print(result,flush=True)

if __name__=="__main__":
    try:
        main()
    except BaseException as e:
        print(json.dumps({"blocked":str(e)[:90]}),flush=True)
        sys.exit(1)
