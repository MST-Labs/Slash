"""Native Slash pilot adapter. No external launcher, AMR import or model invocation."""
import json,os,re,shlex,sys,time
from contextlib import contextmanager
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ant_hooks,initial_work,control,slash,author,scope3,engine3
RUNTIME=Path(__file__).resolve().parent
BASE=RUNTIME.parent
TOKEN=re.compile(r"^[0-9a-f]{64}$")
PAGES=tuple(control.PAGES)
MAX_AGE=7200
AUTH="/slash:academy authorize included-only"
def storage():return scope3.DATA
def main_agent(d):return d.get("agent_type")=="slash" and not d.get("agent_id")
session_id=scope3.sid
def scoped(home,d):return safe_dir(home/"sessions"/session_id(d))
safe_dir=scope3.safe_dir
def atomic(p,obj):
    import uuid
    if p.resolve()!=p or p.is_symlink() or (p.is_file() and p.stat().st_nlink!=1):raise ValueError("Unsafe receipt")
    tmp=p.with_name(p.name+"."+uuid.uuid4().hex+".pending")
    try:
        with tmp.open("x",encoding="utf8") as f:json.dump(obj,f)
        tmp.replace(p)
    finally:
        tmp.unlink(missing_ok=True)
def recommend(task):
    if not isinstance(task,str) or not task.strip():return {"model":"host","effort":"host","reason":"No task classification"}
    sample=task[:4096]
    if re.search(r"\b(architecture|security|migration|critical|production|concurrency|regression|complex|multi[- ]file|failed|audit)\b",sample,re.I):
        return {"model":"opus","effort":"high","reason":"High risk or cross-component reasoning"}
    if re.search(r"\b(format|typo|summarize|explain|lookup|rename|documentation)\b",sample,re.I):
        return {"model":"sonnet","effort":"medium","reason":"Bounded inspection or routine change"}
    return {"model":"host","effort":"host","reason":"Keep current Claude Code selection"}
def route_text(plan,model):
    return "SLASH / ROUTER\nRecommended: "+plan["model"]+" | "+plan["effort"]+"\nReason: "+plan["reason"]+"\nLast model reported by host: "+(model or "Not measured")+"\nAdvisory only. Use Claude's native /model or /effort controls to change the active model."
def auth_folder(home,token,root,clock=time.time,allow_expired=False):
    if not TOKEN.fullmatch(token):raise ValueError("Invalid session token")
    parent=home/"sessions"/token
    if parent.resolve()!=parent or parent.is_symlink() or not parent.is_dir():raise ValueError("Native Academy authorization is missing")
    record=parent/"authorization.json"
    if record.is_symlink() or not record.is_file():raise ValueError("Use the explicit native Academy authorization command")
    x=json.loads(record.read_text("utf8"))
    if x.get("token")!=token or x.get("project")!=initial_work.project_id(root) or not isinstance(x.get("created"),(int,float)) or (not allow_expired and not 0<=clock()-x["created"]<=MAX_AGE):raise ValueError("Native Academy authorization expired or belongs to another project")
    included=parent/"included"
    if included.is_symlink() or not included.is_file() or included.read_text().strip()!=token:raise ValueError("Invalid session receipt")
    return parent
def authorize(d,home,root,guard=None,clock=time.time):
    if not main_agent(d) or d.get("hook_event_name")!="UserPromptSubmit" or d.get("prompt","").strip()!=AUTH:raise ValueError("Owner must explicitly authorize the native Slash session")
    if guard is None:
        exe=initial_work.discover()
        author.billing_guard(exe)
    else:guard()
    folder=scoped(home,d); token=session_id(d)
    f=folder/"included"
    if f.is_symlink():raise ValueError("Unsafe grant marker")
    f.write_text(token,encoding="ascii")
    atomic(folder/"authorization.json",{"token":token,"project":initial_work.project_id(root),"created":clock(),"authorization":"owner confirmed included-only; provider billing guard passed"})
    return token
def local_menu(text,kind="UserPromptSubmit"):
    return {"decision":"block","reason":text,"hookSpecificOutput":{"hookEventName":kind,"suppressOriginalPrompt":True}}
def normalize_display_command(prompt):
    """Recognize common spelling and trailing punctuation only for read-only commands."""
    if not isinstance(prompt,str):return prompt
    match=re.fullmatch(r"/?slash(?::(?:menu|status|router|academy|maintenance|budget|project))?(?:[ \t]+[a-z]+)?[.!?]?",prompt.strip(),re.I)
    if not match:return prompt
    clean=prompt.strip().rstrip(".!?").lower()
    parts=clean.lstrip("/").split()
    if parts[0]=="slash:menu" and len(parts)==2 and parts[1] in (*PAGES,*control.ALIASES):
        return "/"+ " ".join(parts)
    if len(parts)==1 and parts[0] in ("slash","slash:menu","slash:status","slash:router","slash:academy","slash:maintenance","slash:budget","slash:project"):
        return "/"+parts[0]
    return prompt
def display_menu(text):
    return {"continue":False,"stopReason":text,"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","suppressOriginalPrompt":True}}
context=initial_work.hook_context
def revoke(d,home):
    # Expire only this session. Keep all evidence, never rewrite or delete lessons.
    folder=home/"sessions"/session_id(d); marker=folder/"authorization.json"
    if folder.resolve()==folder and marker.is_file() and not marker.is_symlink():
        x=json.loads(marker.read_text("utf8"));x["created"]=0;atomic(marker,x)
def metadata(d,home):
    folder=safe_dir(home/"ant-reviews")
    data=control.session_info(d,folder)
    return data,folder
@contextmanager
def review_lock(folder,token):
    lock=folder/("lock-"+token)
    fd=None
    for _ in range(40):
        try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);break
        except FileExistsError:
            try:
                if not lock.is_symlink() and time.time()-lock.stat().st_mtime>120:lock.unlink()
            except FileNotFoundError:pass
            time.sleep(.025)
    if fd is None:raise ValueError("Review metadata busy; no receipt asserted")
    try:yield
    finally:
        os.close(fd);lock.unlink(missing_ok=True)
def async_review(d,home,root):
    kind=d.get("hook_event_name")
    folder=home/"ant-reviews";sid=session_id(d)
    if not folder.is_dir() or folder.resolve()!=folder:return {}
    marker=folder/sid
    with review_lock(folder,sid):
        if not marker.is_file() or marker.is_symlink():return {}
        raw=marker.read_text("utf8")
        if not raw.startswith("{"):return {}
        pending=json.loads(raw)
        key=pending.get("assignment")
        if not isinstance(key,str):return {}
        response=d.get("tool_response")
        response=response if isinstance(response,dict) else {}
        if kind=="SubagentStart":
            agent=d.get("agent_id")
            if isinstance(agent,str) and re.fullmatch(r"[a-zA-Z0-9_-]{4,39}",agent):
                pending["started_agent"]=agent;atomic(marker,pending)
            return {}
        if kind=="PostToolUse" and d.get("tool_name")=="Agent":
            if response.get("status")!="async_launched":return None
            if (not isinstance(d.get("tool_input"),dict) or d["tool_input"].get("subagent_type")!="slash-critic"
                or pending.get("native_tool")!=initial_work.digest(str(d.get("tool_use_id")))):return {}
            agent=response.get("agentId")
            if not isinstance(agent,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{4,39}",agent):return {}
            pending["native_agent"]=agent
            early=pending.get("early_report",{})
            critique=early.get("digest") if early.get("agent")==agent else None
            atomic(marker,pending)
            if not critique:return {}
        else:
            agent=d.get("agent_id")
            if not isinstance(agent,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{4,39}",agent):return {}
            if kind=="PostToolUse" and d.get("tool_name")=="SubagentHandback":
                message=(d.get("tool_input") or {}).get("message","")
            elif kind=="SubagentStop":message=d.get("last_assistant_message","")
            else:return {}
            if not isinstance(message,str):return {}
            critique=initial_work.critique_digest([{"type":"text","text":message}],key)
            if not critique:return {}
            if not pending.get("native_agent"):
                if pending.get("started_agent")==agent:
                    pending["early_report"]={"agent":agent,"digest":critique};atomic(marker,pending)
                return {}
            if pending["native_agent"]!=agent:return {}
        record={"agent":initial_work.digest(agent),"agentId":agent,"status":"completed","started":pending["started"],"binding":pending["binding"],"assignment":initial_work.digest(initial_work.project_id(root)+key),"critique":critique}
        if re.fullmatch(r"[0-9a-f]{16}",key):
            try:initial_work.tracked_event(root,home,key,pending["binding"],pending["started"],record)
            except ValueError:return {}
        else:atomic(folder/("untracked-"+initial_work.digest(key+sid)+".json"),record)
        marker.write_text("returned","utf8")
        return {}
def deny(reason):
    return {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":reason}}
def academy_owner_control(home,token,args,root):
    if args not in (["session","pause"],["session","stop"]):return None
    auth_folder(home,token,root,allow_expired=True)
    j=author.store(home,lambda s:s["job"])
    if j.get("owner")!=token:raise ValueError("Academy control belongs to another session")
    return author.run(args[1:],home)
def guard_tool(d,home,root):
    tool=d.get("tool_name");args=d.get("tool_input") or {}
    if not isinstance(args,dict):return deny("Malformed tool arguments")
    if d.get("agent_type")=="slash-critic" and tool not in ("Read","Glob","Grep","SubagentHandback"):
        return deny("The independent critic is read-only.")
    def resolve_arg(value):
        p=Path(value)
        lexical=Path(os.path.abspath(p if p.is_absolute() else root/p))
        actual=lexical.resolve()
        if not scope3.same_path(actual,lexical) or lexical.is_symlink() or lexical.is_junction():
            raise ValueError("Linked project path")
        if lexical.is_file() and lexical.stat().st_nlink!=1:
            raise ValueError("Hard-linked project file")
        return actual
    if tool in ("Read","Glob","Grep"):
        val=args.get("file_path") if tool=="Read" else args.get("path",str(root))
        if not isinstance(val,str):return deny("Missing read scope.")
        try:path=resolve_arg(val)
        except (OSError,ValueError):return deny("Unsafe linked path.")
        readonly_refs=(BASE,scope3.GLOBAL/"skills")
        if not path.is_relative_to(root) and not (main_agent(d) and any(path.is_relative_to(x) for x in readonly_refs)):
            return deny("Read outside authorized project scope.")
    if tool in ("Write","Edit","MultiEdit","NotebookEdit"):
        val=args.get("file_path",args.get("notebook_path"))
        if not isinstance(val,str) or not val:return deny("Missing write scope.")
        try:path=resolve_arg(val)
        except (OSError,ValueError):return deny("Unsafe linked path.")
        if path.is_relative_to(BASE) or path.is_relative_to(home) or path.is_relative_to(scope3.GLOBAL):
            try:
                folder=auth_folder(home,session_id(d),root)
                job=author.store(home,lambda s:s["job"])
                allowed=(main_agent(d) and tool=="Write" and job.get("status")=="running" and job.get("owner")==session_id(d) and job.get("token") and path==author.file_for(folder,job))
            except (ValueError,OSError):allowed=False
            if not allowed:return deny("Managed Slash files and grant records are protected.")
        elif not path.is_relative_to(root):return deny("Write outside the session project is not allowed.")
    if tool in ("Bash","PowerShell"):
        command=str(args.get("command",""));lower=command.lower().replace(chr(92),"/")
        if any(x in lower for x in ("native.py","slash-runtime","native-data","slash-v3","slash3")):
            # Pilot defense-in-depth; shell text matching is not a security sandbox.
            if any(c in command for c in (";","&","|","<",">","$",chr(96),chr(10),chr(13))):return deny("Use one literal Slash companion command, without chaining or expansion.")
            try:parts=shlex.split(command,posix=True)
            except ValueError:return deny("Invalid companion command quoting")
            if len(parts)<5 or parts[1:3]!=["-I","-B"] or Path(parts[0]).resolve()!=Path(sys.executable).resolve():return deny("Use the exact trusted Slash interpreter and companion.")
            script=Path(parts[3]).resolve()
            if script==RUNTIME/"native.py":
                if not main_agent(d) or len(parts)<7 or parts[4]!="academy" or parts[5]!=session_id(d):return deny("Native Academy command must use the current authorized session.")
                if parts[6:] in (["session","pause"],["session","stop"]):
                    try:auth_folder(home,parts[5],root,allow_expired=True)
                    except (ValueError,OSError):return deny("Academy control belongs to another project.")
                    if author.store(home,lambda s:s["job"].get("owner"))!=parts[5]:return deny("Training belongs to another session.")
                else:
                    try:auth_folder(home,parts[5],root)
                    except (ValueError,OSError):return deny("Native Academy authorization absent or expired.")
            elif script!=RUNTIME/"slash.py" or not main_agent(d):return deny("Only the main Slash agent may use the approved companion.")
            else:
                argv=parts[4:]
                if argv[:1]==["--brief"]:argv=argv[1:]
                if not argv:return deny("Missing companion command")
                if any(x=="--approved" or x.startswith("--approved=") for x in argv) or argv[:2] in (["state","clear"],["state","legacy-export"],["learn","promote"],["learn","rollback"]):return deny("Owner-only operation. No agent approval flags.")
                if argv[:2]==["memory","--global"] and argv[2:] not in (["list"],["export"]):return deny("Global memory mutation belongs to the owner.")
                if argv[:1]==["academy"]:
                    read_only=(len(argv)==1 or argv[1:] in (["menu"],["panel"],["progress"],["review"],["curriculum"],["offline","progress"],["offline","review"],["offline","menu"],["antpath"]) or (len(argv)==3 and argv[1]=="solution"))
                    if not read_only:return deny("Use the session-authorized native.py Academy controls for mutations.")
                    return None
                read_only=(argv[0] in ("help","route","resume","report","show","search","lookup","health") and (argv[0]!="health" or len(argv)==1)) or argv==["state","export"] or argv[:2] in (["memory","list"],["memory","export"],["memory","--global"],["learn","history"]) or (argv[0]=="map" and "--save" not in argv)
                if not read_only:
                    try:scope3.claim_writer(home,d,root)
                    except (OSError,ValueError) as exc:return deny(str(exc))
    return None
def handle(d,home=None,guard=None,parent=None):
    if not isinstance(d,dict):raise ValueError("Bad hook data")
    if not main_agent(d) and d.get("agent_type")!="slash-critic":return {}
    home=Path(home or storage());parent=parent or scope3.PROJECTS
    kind=d.get("hook_event_name")
    if kind=="Stop" and d.get("stop_hook_active"):return {}
    try:observed=scope3.project_for(d["cwd"],parent)
    except (OSError,ValueError,KeyError):observed=None
    root=scope3.load_binding(home,d,parent)
    if observed is not None and scope3.local_override(observed,Path(d["cwd"]).resolve()):
        if root is None:return {}
        if kind=="UserPromptSubmit":return local_menu("A new project-local Slash definition conflicts with the active session. Start a fresh session after reviewing it.")
        if kind=="PreToolUse":return deny("Active Slash session cannot change agent scope.")
        return {}
    if d.get("agent_id"):
        if root is None or d.get("agent_type")!="slash-critic":return {}
        if kind=="PreToolUse":
            return guard_tool(d,home,root) or {}
        return async_review(d,home,root) or {}
    if not main_agent(d):return {}
    if observed is not None and scope3.project_hook_conflict(observed,Path(d["cwd"]).resolve()):
        if kind=="UserPromptSubmit":return local_menu("Project-local Slash hook conflicts with the global installation. Review the project before proceeding.")
        if kind=="PreToolUse":return deny("Conflicting local Slash hook.")
        return {}
    if kind=="SessionStart" and observed is not None:
        initial_work.verify_runtime(BASE)
        scope3.bind(home,d,observed)
        root=observed
        metadata(d,home)
        return context("Slash 3 native foundation ready for this project. /slash:menu. No launcher. Actual model selection stays with Claude Code.",kind)
    if root is None or observed!=root:
        if kind=="UserPromptSubmit":return local_menu("Slash project binding missing or mismatched. Start a fresh @slash session in an individual project in your configured projects directory.")
        if kind=="PreToolUse":return deny("Slash project scope mismatch.")
        return {}
    d={**d,"cwd":str(root)}
    if kind=="SessionEnd":
        scope3.release_writer(home,d,root);revoke(d,home);return {}
    if kind=="PostModelSwitch":
        revoke(d,home);metadata(d,home);return {}
    if kind=="UserPromptSubmit":
        initial_work.verify_runtime(BASE)
        data,folder=metadata(d,home);p=d.get("prompt","").strip();p=normalize_display_command(p)
        if p=="/slash-academy":p="/slash:academy"
        elif p.startswith("/slash-academy "):
            tail=p[len("/slash-academy "):]
            if tail.startswith(("train ","improve","evaluate","session ")):p="/slash:academy "+tail
        if p=="/slash:budget.":p="/slash:budget"
        if p=="/slash:budget clear":
            engine3.set_budget(home,d,None)
            return local_menu("Slash soft token budget cleared. Provider limits remain unchanged.")
        if re.fullmatch(r"/slash:budget [0-9]{4,8}",p):
            cap=engine3.set_budget(home,d,int(p.split()[1]))
            return local_menu(f"Slash session advisory token budget: {cap:,}. Not a provider hard cap.")
        if p=="/slash:budget":
            return display_menu(control.render(root,home,"tokens",data))
        if p.startswith("/slash:budget "):
            return local_menu("Use /slash:budget, /slash:budget 1000..10000000, or /slash:budget clear. This is a soft advisory, not a provider limit.")
        if p=="/slash:project":
            return display_menu(control.render(root,home,"project",data))
        if p=="/slash:project recover after-stop":
            result=scope3.recover_writer(home,d,root)
            return local_menu(result+" Previous assignment evidence retained. Inspect /slash:menu project before continuing.")
        if p.startswith("/slash:project "):
            return local_menu("Use /slash:project to see status. Owner recovery is /slash:project recover after-stop only after closing the old session.")
        if p in ("/slash","/slash:status","/slash:menu"):
            return display_menu(control.render(root,home,"overview",data))
        if p.startswith("/slash:menu "):
            page=p.split(maxsplit=1)[1]
            return display_menu(control.render(root,home,page,data))
        if p=="/slash:router" or p.startswith("/slash:router "):
            return display_menu(route_text(recommend(p[len("/slash:router"):]),data.get("model")))
        if p=="/slash:maintenance":
            return display_menu("SLASH / MAINTENANCE\nManaged file integrity: verified\nScope: global native foundation, bound project only\nExisting user rules, settings and status line: preserved\nNo repairs or promotions performed automatically without evidence and approval.")
        if p=="/slash:academy":
            return display_menu(control.render(root,home,"academy",data)+"\nAuthorize this session only after checking Usage Credits OFF and Fast mode OFF:\n"+AUTH)
        if p==AUTH:
            token=authorize(d,home,root,guard)
            return local_menu("Native Academy authorization recorded for this session (up to 2 hours). Use /slash:academy train one. No model request, no billing change.")
        if p.startswith("/slash:academy "):
            # Validating grant before the request reaches the model prevents silent fallback.
            tail=p[len("/slash:academy "):]
            if tail in ("session pause","session stop"):
                try:r=academy_owner_control(home,session_id(d),tail.split(),root)
                except ValueError as exc:return local_menu("Academy control blocked: "+str(exc))
                return local_menu("Academy "+r["job"]["status"]+". No model call.")
            paid_work=tail.startswith(("train ","improve","evaluate","session resume"))
            if paid_work:
                token=session_id(d)
                try:auth_folder(home,token,root)
                except (ValueError,OSError) as exc:return local_menu("Academy blocked: "+str(exc)+". "+AUTH)
                return context("Native Academy session verified. Use the existing academy workflow; invoke native.py academy "+token+" followed by the validated literal subcommand. Never run candidate code on host. No API/provider calls.",kind)
        plan=recommend(p)
        original=initial_work.event(data,folder,home)
        msg=original.get("hookSpecificOutput",{}).get("additionalContext","")
        # Only fixed vocabulary leaves the router, never prompt contents.
        return context(msg+" Slash Router advisory: "+plan["model"]+"/"+plan["effort"]+". Host model remains unchanged."+engine3.budget_notice(home,data),kind)
    if kind=="Stop":
        state=slash.execute(["state","export"],root,home)
        if initial_work.eligible(state.get("task")):
            scope3.release_writer(home,d,root);return {}
        folder=safe_dir(home/"ant-reviews");marker=folder/session_id(d)
        if marker.is_file() and not marker.is_symlink():
            raw=marker.read_text("utf8")
            if raw.startswith("{") and json.loads(raw).get("native_agent"):
                return {}
        return initial_work.event(d,folder,home)
    if kind=="PostToolUse" and d.get("tool_name")=="Agent":
        result=d.get("tool_response")
        if isinstance(result,dict) and result.get("status")=="async_launched":
            return async_review(d,home,root) or {}
    if kind=="PostToolUse" and d.get("tool_name")=="Write":
        try:
            token=session_id(d);folder=auth_folder(home,token,root)
            if author.capture(d,folder,home):
                return context("Slash draft recorded. Run the native Academy check on this exact version.",kind)
        except (ValueError,OSError):pass
    if kind=="PreToolUse":
        blocked=guard_tool(d,home,root)
        if blocked:return blocked
        result=ant_hooks.handle(d,home)
        if not result and d.get("tool_name")=="Agent":
            folder=safe_dir(home/"ant-reviews");marker=folder/session_id(d)
            with review_lock(folder,session_id(d)):
                if marker.is_file() and not marker.is_symlink():
                    raw=marker.read_text("utf8")
                    if raw.startswith("{"):
                        pending=json.loads(raw);pending["native_tool"]=initial_work.digest(str(d["tool_use_id"]));atomic(marker,pending)
        return result
    if kind in ("PostToolUse","PostToolUseFailure","PreCompact"):
        return ant_hooks.handle(d,home)
    return {}
def academy_cli(token,args,home=None):
    home=home or storage();root=scope3.project_for(Path.cwd())
    literal=[["train","one"],["train","all"],["train","weaknesses"],["improve"],["evaluate"],["inspect"],["check"],["submit"],["session","pause"],["session","resume"],["session","stop"]]
    bounded=(len(args)==3 and args[:2]==["train","autonomous"] and re.fullmatch(r"(?:[1-9]|[1-9][0-9]|1[01][0-9]|120)m|[12]h",args[2]))
    if list(args) not in literal and not bounded:raise ValueError("Unsupported native Academy command")
    control_result=academy_owner_control(home,token,args,root)
    if control_result is not None:return control_result
    folder=auth_folder(home,token,root)
    if args[:1]==["session"]:
        j=author.store(home,lambda s:s["job"])
        if j.get("owner")!=token:raise ValueError("Academy control belongs to another session")
    # Existing author.py verifies the same included marker and all original evaluator gates.
    old=os.environ.get("MST_SLASH_SESSION");os.environ["MST_SLASH_SESSION"]=str(folder)
    try:return slash.execute(["academy",*args],root,home)
    finally:
        if old is None:os.environ.pop("MST_SLASH_SESSION",None)
        else:os.environ["MST_SLASH_SESSION"]=old
if __name__=="__main__":
    try:
        if sys.argv[1:2]==["hook"]:
            data=json.load(sys.stdin.buffer)
            print(json.dumps(handle(data)))
        elif sys.argv[1:2]==["academy"] and len(sys.argv)>=4:
            print(json.dumps(academy_cli(sys.argv[2],sys.argv[3:]),indent=2))
        elif sys.argv[1:2]==["router"]:
            print(route_text(recommend(" ".join(sys.argv[2:])),None))
        else:raise ValueError("Use Slash native menu within an authorized session")
    except Exception as exc:
        print("Slash 3 native foundation: "+(str(exc) if isinstance(exc,ValueError) else "Unavailable or invalid session"),file=sys.stderr)
        kind=locals().get("data",{}).get("hook_event_name") if isinstance(locals().get("data"),dict) else None
        if kind in ("Stop","SubagentStop","PostToolUse","PostToolUseFailure","SessionStart","PostModelSwitch","SubagentStart","PreCompact"):
            sys.exit(0)
        sys.exit(2)
