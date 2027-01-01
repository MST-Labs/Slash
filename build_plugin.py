"""Generate a deterministic Claude plugin ZIP from the canonical release."""
import argparse, hashlib, json, re, shutil, stat, zipfile, struct, zlib
from pathlib import Path
from install import verify_source, safe, read, dump, inventory, PROJECT_KEYS

ROOT=Path(__file__).resolve().parent

def write(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(b if isinstance(b,bytes) else b.encode("utf8"))

def adapt(s):
    for key in ("map","memory","report","search","academy"):
        s=s.replace("/slash-"+key,"/slash-native:slash-"+key)
    return s.replace("/slash:", "/slash-native:").replace("@slash","@slash-native:engineer").replace("slash-critic","slash-native:critic").replace("@@PYTHON@@","PYTHON_FROM_READY_CONTEXT").replace("@@PACKAGE@@",chr(36)+"{CLAUDE_PLUGIN_ROOT}")

def icon_png():
    # Original geometric artwork, generated without image dependencies.
    n=512
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data)&0xffffffff)
    lines=[]
    for y in range(n):
        line=bytearray([0])
        for x in range(n):
            col=(12,16,24)
            if 90<=y<=422:
                mid=256+(256-y)*0.46
                if abs(x-mid)<=44: col=(245,247,250)
                if 55<=x-mid<=74: col=(213,0,28)
            line.extend(col)
        lines.append(bytes(line))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",n,n,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(lines),9))+chunk(b"IEND",b"")

def make_plugin(out):
    verify_source(ROOT)
    out=safe(out)
    if out.exists(): raise ValueError("Use a new empty build directory")
    out.mkdir(parents=True)
    runtime=out/"slash-runtime"
    shutil.copytree(ROOT/"package/slash-runtime",runtime)
    p=runtime/"scope3.py"
    s=p.read_text("utf8")
    before='CONFIG=Path(__file__).with_name("installation.json")'
    if s.count(before)!=1: raise ValueError("Canonical scope layout changed")
    s=s.replace(before,'CONFIG=Path(os.environ["LOCALAPPDATA"])/"MST Services"/"SlashPlugin"/"installation.json"')
    needle='    cfg=json.loads(CONFIG.read_text("utf8"))'
    if s.count(needle)!=1: raise ValueError("Canonical configuration loader changed")
    s=s.replace(needle,'    if CONFIG.resolve()!=CONFIG or CONFIG.is_symlink() or not CONFIG.is_file() or CONFIG.stat().st_nlink!=1:raise ValueError("Unsafe or absent plugin configuration")\n'+needle)
    write(p,s)
    write(runtime/"plugin_adapter.py",read(ROOT/"plugin_adapter.py"))
    iw=runtime/"initial_work.py"
    iwt=iw.read_text("utf8")
    if iwt.count('log.update(reviewer="slash-critic"')!=1: raise ValueError("Review schema changed")
    write(iw,iwt.replace('log.update(reviewer="slash-critic"','log.update(reviewer="slash-native:critic"'))
    rows=json.loads(read(runtime/"registry.json"))
    if len({r["id"] for r in rows})!=len(rows): raise ValueError("Duplicate reference ID")
    write(runtime/"lookup.json",dump([{k:r[k] for k in PROJECT_KEYS} for r in rows]))
    manifest={"name":"slash-native","displayName":"Slash Native","version":"3.0.1",
        "description":"Local-first engineering with ECC references, AntPath, token awareness, verified learning and independent review. Windows native runtime; Chat supports guide skills only.",
        "author":{"name":"MST Services"},"repository":"https://github.com/MST-Labs/Slash",
        "homepage":"https://github.com/MST-Labs/Slash","license":"MIT",
        "keywords":["engineering","agent","testing","token-optimization","local-first"],
        "userConfig":{"projects":{"type":"directory","title":"Projects folder","description":"Dedicated local parent folder containing individual projects. Configure in Windows Claude Code.","required":False}}}
    write(out/".claude-plugin/plugin.json",dump(manifest))
    write(out/".claude-plugin/icon.png",icon_png())
    hooks=json.loads(read(ROOT/"package/settings.json"))
    for event,groups in hooks["hooks"].items():
        for group in groups:
            if event in ("SubagentStart","SubagentStop"): group["matcher"]="^slash-native:critic$"
            for hook in group["hooks"]:
                hook.pop("onFailure",None)
                hook["command"]="py"
                hook["args"]=["-3.13","-I","-B",chr(36)+"{CLAUDE_PLUGIN_ROOT}/slash-runtime/plugin_adapter.py"]
    write(out/"hooks/hooks.json",dump(hooks))
    for file,name in (("slash.md","engineer"),("slash-critic.md","critic")):
        text=adapt((ROOT/"package/agents"/file).read_text("utf8"))
        text=re.sub(r"(?m)^name:.*$","name: "+name,text,count=1)
        if name=="engineer":
            text=text.replace("You are Slash,","You are Slash Native,",1)
            _,_,body=text.partition("\n---\n")
            head=text[:len(text)-len(body)]
            text=head+"**Startup gate:** Do not read, edit, run commands, delegate or claim native readiness unless the current main session has the real SessionStart hook context SLASH NATIVE READY with exact companion paths. If absent, explain configuration and Python 3.13 requirements. If an existing standalone Slash is detected, use the existing @slash installation instead. Replace the illustrative PYTHON_FROM_READY_CONTEXT prefix with the exact literal quoted executable reported by the hook. Do not start another Claude process. Any internal legacy reference to slash-critic means the exact namespaced slash-native:critic; never call a bare agent.\n\n"+body
        write(out/"agents"/(name+".md"),text)
    for p in (ROOT/"package/skills").glob("*/SKILL.md"):
        text=adapt(p.read_text("utf8"))
        _,_,body=text.partition("\n---\n")
        head=text[:len(text)-len(body)]
        text=head+"Use only in a native Slash session with verified readiness and the exact literal companion path. In ordinary Chat, Cowork or unconfigured sessions explain the feature and do not claim local operation. Do not run mutation commands in an unbound session.\n\n"+body
        write(out/"skills"/p.parent.name/"SKILL.md",text)
    for p in (ROOT/"package/commands/slash").glob("*.md"):
        text=adapt(p.read_text("utf8"))
        text=text.replace("If the native hook did not handle this,","If the native hook did not handle this, do not claim the runtime ran. If the standalone installation exists, use its unprefixed local menu. Otherwise,")
        _,_,body=text.partition("\n---\n")
        head=text[:len(text)-len(body)]
        text=head+"Use only in the current native Slash session with verified SLASH NATIVE READY and exact literal companion paths. If no readiness was observed, explain how to open the existing standalone or configured native agent. Do not execute local runtime operations from Chat, Cowork or ordinary/unbound Claude sessions.\n\n"+body
        write(out/"commands"/p.name,text)
    write(out/"skills/start/SKILL.md",read(ROOT/"plugin-start.md"))
    write(out/"README.md",read(ROOT/"PLUGIN-README.md"))
    write(out/"LICENSE",read(ROOT/"LICENSE"))
    hashes=inventory(out)
    write(runtime/"manifest.json",dump({"product":"MST Services Slash","version":"3.0.1-preview","status":"active","hashes":hashes}))
    return out

def zip_plugin(out,archive):
    out=safe(out);archive=safe(archive)
    if archive.exists(): raise ValueError("Refusing to overwrite an existing plugin ZIP")
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                safe(p)
                info=zipfile.ZipInfo(p.relative_to(out).as_posix(),(2027,1,1,0,0,0))
                info.compress_type=zipfile.ZIP_DEFLATED
                info.external_attr=(stat.S_IFREG|0o644)<<16
                z.writestr(info,read(p))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None or ".claude-plugin/plugin.json" not in z.namelist(): raise ValueError("Invalid archive")
    return hashlib.sha256(archive.read_bytes()).hexdigest()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--zip",type=Path,required=True)
    a=parser.parse_args()
    make_plugin(a.out)
    print(zip_plugin(a.out,a.zip))
