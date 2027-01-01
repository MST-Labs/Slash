"""Host bridge for the canonical Slash runtime, scoped to only this plugin."""
import json, os, re, sys, hashlib
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
MAIN="slash-native:engineer"
CRITIC="slash-native:critic"

def response(kind,reason):
    if kind=="PreToolUse":
        return {"hookSpecificOutput":{"hookEventName":kind,"permissionDecision":"deny","permissionDecisionReason":reason}}
    if kind=="UserPromptSubmit":
        return {"continue":False,"stopReason":reason,"hookSpecificOutput":{"hookEventName":kind,"suppressOriginalPrompt":True}}
    if kind=="SessionStart":
        return {"hookSpecificOutput":{"hookEventName":kind,"additionalContext":reason}}
    return {}

def safe(raw):
    p=Path(raw)
    if not p.is_absolute() or p.resolve()!=p or p.is_symlink() or p.is_junction():
        raise ValueError("A canonical absolute Windows path is required.")
    if any(c in str(p) for c in ('"', "'", "$", chr(96), "\n", "\r", ";", "&", "|", "<", ">", "%", "!")):
        raise ValueError("Unsupported shell metacharacter in path.")
    return p

def configuration():
    if os.name!="nt" or sys.version_info<(3,13):
        raise ValueError("Full Slash requires local Windows and Python 3.13 or newer. Chat has guide skills only.")
    user=safe(str(Path.home().resolve()))
    global_dir=safe(str(user/".claude"))
    local=safe(os.environ["LOCALAPPDATA"])
    if any((global_dir/s).exists() for s in ("slash-v3","slash-runtime","agents/slash.md","agents/slash-critic.md")):
        raise ValueError("Existing standalone Slash detected. Keep using @slash and /slash:menu; this plugin does not replace or migrate it.")
    settings=global_dir/"settings.json"
    if settings.exists():
        if safe(str(settings)).stat().st_nlink!=1: raise ValueError("Unsafe Claude settings file.")
        raw=json.dumps(json.loads(settings.read_text("utf-8-sig")).get("hooks",{})).lower()
        if "slash-runtime" in raw or "slash-v3" in raw: raise ValueError("Existing standalone Slash hooks detected.")
    raw=os.environ.get("CLAUDE_PLUGIN_OPTION_PROJECTS","")
    if not raw:
        raise ValueError("Configure the dedicated Projects directory in Claude Code /plugin > Installed > Slash Native > Configure.")
    projects=safe(raw)
    home=safe(str(local/"MST Services"/"SlashPlugin"))
    if (not projects.is_dir() or projects==user or user.is_relative_to(projects)
        or any(projects.is_relative_to(p) or p.is_relative_to(projects) for p in (global_dir,local,home,BASE))):
        raise ValueError("Choose a dedicated projects folder, not the home, system, Claude or data folder.")
    config=home/"installation.json"
    expected={"global_dir":str(global_dir),"projects":str(projects),"data_dir":str(home/"data")}
    if config.exists() and (safe(str(config)).stat().st_nlink!=1 or json.loads(config.read_text("utf8"))!=expected):
        raise ValueError("Local Slash Plugin configuration differs. Retain the original data; do not silently rebind.")
    return home,config,expected

def verify():
    m=BASE/"slash-runtime"/"manifest.json"
    if safe(str(m)).stat().st_nlink!=1: raise ValueError("Unsafe plugin manifest")
    raw=json.loads(m.read_text("utf8"))
    if raw.get("product")!="MST Services Slash" or raw.get("status")!="active" or raw.get("version")!="3.0.1-preview":
        raise ValueError("Unexpected plugin release")
    files={p.relative_to(BASE).as_posix():p for p in BASE.rglob("*") if p.is_file() and p!=m and "__pycache__" not in p.parts}
    if set(files)!=set(raw["hashes"]): raise ValueError("Plugin inventory differs")
    for k,p in files.items():
        if safe(str(p)).stat().st_nlink!=1 or hashlib.sha256(p.read_bytes()).hexdigest()!=raw["hashes"][k]:
            raise ValueError("Plugin integrity failed")

def initialize(home,config,expected):
    verify()
    safe(str(Path(sys.executable).resolve()))
    home.mkdir(parents=True,exist_ok=True)
    if not config.exists():
        try:
            with config.open("x",encoding="utf8") as f: json.dump(expected,f)
        except FileExistsError: pass
    configuration()

def translated(d):
    out=dict(d)
    out["agent_type"]={MAIN:"slash",CRITIC:"slash-critic"}[d["agent_type"]]
    prompt=out.get("prompt")
    if isinstance(prompt,str):
        prompt=re.sub(r"^/slash-native:slash-academy(?=\s|$)","/slash-native:academy",prompt.strip(),count=1)
        out["prompt"]=re.sub(r"^/slash-native:(?=(?:menu|status|router|academy|maintenance|budget|project)(?:\s|[.!?]|$))","/slash:",prompt.strip(),count=1)
    args=out.get("tool_input")
    if isinstance(args,dict) and out.get("tool_name")=="Agent":
        out["tool_input"]=dict(args,subagent_type="slash-critic" if args.get("subagent_type")==CRITIC else "foreign-agent")
    return out

def display(v):
    if isinstance(v,str):
        for key in ("map","memory","report","search"):
            v=v.replace("/slash-"+key,"/slash-native:slash-"+key)
        return v.replace("/slash:", "/slash-native:").replace("@slash","@slash-native:engineer").replace("slash-critic",CRITIC)
    if isinstance(v,list): return [display(x) for x in v]
    if isinstance(v,dict): return {k:display(x) for k,x in v.items()}
    return v

def handle(d):
    if not isinstance(d,dict) or d.get("agent_type") not in (MAIN,CRITIC): return {}
    kind=d.get("hook_event_name")
    if d["agent_type"]==MAIN and d.get("agent_id"):
        return response(kind,"Slash Native must run as the main session agent, not a delegated worker.")
    try:
        home,config,expected=configuration()
        if kind=="SessionStart" and d["agent_type"]==MAIN:
            # Do not initialize state from an unapproved or broad project.
            cwd=safe(d["cwd"])
            projects=Path(expected["projects"])
            if not cwd.is_dir() or cwd==projects or not cwd.is_relative_to(projects):
                raise ValueError("Select an individual project in the configured Projects folder.")
            initialize(home,config,expected)
        if not config.is_file(): raise ValueError("Start a fresh configured Slash Native main session.")
        sys.path.insert(0,str(BASE/"slash-runtime"))
        import native
        if d["agent_type"]==CRITIC and (not d.get("agent_id") or not native.scope3.load_binding(native.storage(),d)):
            return response(kind,"No bound Slash Native assignment; critic is unavailable.")
        result=display(native.handle(translated(d)))
        if kind=="SessionStart" and d["agent_type"]==MAIN:
            context=result.get("hookSpecificOutput",{}).get("additionalContext","")
            if "native foundation ready" not in context:
                return response(kind,"Slash Native could not bind this project. Check the project and configuration.")
            prefix='"'+Path(sys.executable).resolve().as_posix()+'" -I -B "'+(BASE/"slash-runtime").as_posix()
            result["hookSpecificOutput"]["additionalContext"]+=('\nSLASH NATIVE READY. Use exact companion prefix: '+prefix+'/slash.py". For Academy: '+prefix+'/native.py". Use /slash-native:menu.')
        return result
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:
        reason=str(e) if isinstance(e,ValueError) else "Local Slash Native runtime unavailable; inspect setup and integrity."
        return response(kind,reason)

def main():
    try:
        raw=sys.stdin.buffer.read(4_000_001)
        if len(raw)>4_000_000: raise ValueError("Event too large")
        d=json.loads(raw)
    except (ValueError,UnicodeError):
        print("{}");return
    try: print(json.dumps(handle(d),ensure_ascii=True))
    except Exception: print(json.dumps(response(d.get("hook_event_name") if isinstance(d,dict) else "", "Slash Native cannot verify this session.")))

if __name__=="__main__": main()
