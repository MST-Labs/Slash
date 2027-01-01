"""Global native project binding. No ambient home access or cross-project session reuse."""
import hashlib,json,os,re,time
from pathlib import Path
CONFIG=Path(__file__).with_name("installation.json")
def configured_paths():
    cfg=json.loads(CONFIG.read_text("utf8"))
    paths=[Path(cfg[k]) for k in ("global_dir","projects","data_dir")]
    if any(not p.is_absolute() or p.resolve()!=p or p.is_symlink() or p.is_junction() for p in paths):
        raise ValueError("Invalid Slash installation paths")
    return paths
GLOBAL,PROJECTS,DATA=configured_paths()
USER=GLOBAL.parent
PACKAGE=GLOBAL/"slash-v3"
EVENTS=("SessionStart","UserPromptSubmit","PreToolUse","PostToolUse","PostToolUseFailure","PreCompact","PostModelSwitch","Stop","SubagentStart","SubagentStop")
def digest(s):return hashlib.sha256(s.encode("utf8")).hexdigest()
def same_path(a,b):return os.path.normcase(str(a))==os.path.normcase(str(b))
def safe_dir(p):
    p=Path(p).absolute()
    if not same_path(p.resolve(),p) or p.is_symlink() or p.is_junction():raise ValueError("Linked project or storage path")
    p.mkdir(parents=True,exist_ok=True);return p
def project_for(cwd,parent=PROJECTS):
    p=Path(cwd).absolute();root_parent=Path(parent).resolve(strict=True)
    if not same_path(p.resolve(strict=True),p) or not p.is_dir() or p.is_symlink() or p.is_junction():raise ValueError("Invalid or linked selected project")
    if not p.is_relative_to(root_parent) or p==root_parent:raise ValueError("Select an individual project in the configured projects directory")
    root=root_parent/p.relative_to(root_parent).parts[0]
    if root.is_symlink() or root.is_junction() or not same_path(root.resolve(strict=True),root):raise ValueError("Linked project root")
    return root
def local_override(root,observed=None):
    child=Path(observed or root)
    dirs=[p for p in (child,*child.parents) if p.is_relative_to(root)]
    for p in dirs:
        folder=p/".claude/agents"
        if not folder.exists():continue
        if folder.is_symlink() or folder.is_junction() or not same_path(folder.resolve(),folder):return True
        for f in folder.rglob("*.md"):
            if f.is_symlink() or f.is_junction() or not same_path(f.resolve(),f):return True
            if f.stem.lower() in ("slash","slash-critic"):return True
            with f.open("rb") as h:
                header=h.read(16384).decode("utf-8-sig",errors="replace").replace("\r\n","\n").lstrip()
            meta=header[3:].partition("\n---")[0] if header.startswith("---") else ""
            if re.search(r"(?im)^\s*name\s*:\s*[\x22\x27]?slash(?:-critic)?[\x22\x27]?(?:\s|$)",meta):return True
    return False
def identity(root):
    st=root.stat()
    return digest(json.dumps([os.path.normcase(str(root)),st.st_dev,st.st_ino,getattr(st,"st_birthtime_ns",None)]))
def sid(d):
    x=d.get("session_id")
    if not isinstance(x,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{4,128}",x):raise ValueError("Invalid host session")
    return digest(x)
def binding_path(home,d,create=False):
    folder=home/"native-bindings"
    if create:folder=safe_dir(folder)
    elif not same_path(folder.resolve(),folder) or folder.is_symlink():raise ValueError("Linked binding store")
    return folder/(sid(d)+".json")
def load_binding(home,d,parent=PROJECTS):
    f=binding_path(home,d)
    if not f.exists():return None
    if not f.is_file() or f.is_symlink() or f.is_junction() or f.stat().st_nlink!=1:raise ValueError("Unsafe binding record")
    data=json.loads(f.read_text("utf8"))
    root=project_for(data["root"],parent)
    if data["project"]!=identity(root):raise ValueError("Project identity changed")
    return root
def bind(home,d,root):
    f=binding_path(home,d,True)
    if f.exists():
        if f.is_symlink() or f.is_junction() or not f.is_file() or f.stat().st_nlink!=1:raise ValueError("Unsafe binding record")
        old=json.loads(f.read_text("utf8"))
        if old.get("project")!=identity(root):raise ValueError("A session cannot change project")
        return
    record={"root":str(root),"project":identity(root),"created":time.time()}
    with f.open("x",encoding="utf8") as h:json.dump(record,h)
def project_hook_conflict(root,observed):
    for p in (observed,*observed.parents):
        if not p.is_relative_to(root):continue
        for name in ("settings.json","settings.local.json"):
            f=p/".claude"/name
            if not f.exists():continue
            if f.is_symlink() or f.is_junction() or not same_path(f.resolve(),f):return True
            try:hooks=json.loads(f.read_text("utf-8-sig")).get("hooks",{})
            except (OSError,ValueError,TypeError):return True
            raw=json.dumps(hooks).lower().replace(chr(92),"/")
            if "slash-runtime" in raw or "slash-v3" in raw:return True
    return False
def claim_writer(home,d,root):
    folder=safe_dir(home/"project-writers")
    f=folder/(identity(root)+".json");token=sid(d)
    try:
        with f.open("x",encoding="utf8") as h:json.dump({"session":token,"project":identity(root)},h)
    except FileExistsError:
        if f.is_symlink() or f.is_junction() or not f.is_file() or f.stat().st_nlink!=1:raise ValueError("Unsafe project writer record")
        record=json.loads(f.read_text("utf8"))
        if record!={"session":token,"project":identity(root)}:raise ValueError("Another Slash session owns the project ledger. Complete it or use the owner's verified recovery procedure.")
    return f
def release_writer(home,d,root):
    f=home/"project-writers"/(identity(root)+".json")
    if f.is_file() and not f.is_symlink() and not f.is_junction() and f.stat().st_nlink==1:
        if json.loads(f.read_text("utf8"))=={"session":sid(d),"project":identity(root)}:f.unlink()
def recover_writer(home,d,root):
    # This is an exact, owner-typed recovery command after the previous session has ended.
    if d.get("prompt","").strip()!="/slash:project recover after-stop" or d.get("agent_id") or d.get("agent_type")!="slash":raise ValueError("Owner recovery command required")
    f=home/"project-writers"/(identity(root)+".json")
    if not f.exists():return "No stuck writer record."
    if f.is_symlink() or f.is_junction() or not f.is_file() or f.stat().st_nlink!=1:raise ValueError("Unsafe writer record")
    old=json.loads(f.read_text("utf8"))
    if old.get("project")!=identity(root):raise ValueError("Writer project mismatch")
    archive=safe_dir(home/"writer-recovery")/(identity(root)+"-"+str(time.time_ns())+".json")
    os.rename(f,archive)
    return "Writer record archived by explicit owner recovery."
def package_verify(base):
    m=base/"slash-runtime/manifest.json"
    if m.is_symlink() or not same_path(m.resolve(),m):raise ValueError("Unsafe Slash manifest")
    data=json.loads(m.read_text("utf8"))
    if data.get("status")!="active" or data.get("product")!="MST Services Slash" or data.get("version")!="3.0.1-preview":raise ValueError("Slash 3 package is not active")
    expected=set(data["hashes"])
    actual={p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file() and p!=m and "__pycache__" not in p.parts}
    if expected!=actual:raise ValueError("Unexpected package inventory")
    for key in expected:
        p=base/key
        if not p.is_relative_to(base) or p.is_symlink() or not same_path(p.resolve(),p) or not p.is_file() or p.stat().st_nlink!=1 or hashlib.sha256(p.read_bytes()).hexdigest()!=data["hashes"][key]:raise ValueError("Changed Slash package file")
    if same_path(base,PACKAGE):
        active=json.loads((GLOBAL/"settings.json").read_text("utf-8-sig")).get("hooks",{})
        required=json.loads((base/"settings.json").read_text("utf8"))["hooks"]
        for event,groups in required.items():
            for group in groups:
                if active.get(event,[]).count(group)!=1:raise ValueError("Global Slash hook missing or duplicated")
        for key in expected:
            if key.startswith(("agents/","commands/","skills/")):
                p=GLOBAL/key
                if not p.is_file() or p.is_symlink() or not same_path(p.resolve(),p) or p.stat().st_nlink!=1 or hashlib.sha256(p.read_bytes()).hexdigest()!=data["hashes"][key]:raise ValueError("Global Slash definition differs from package")
    return data
