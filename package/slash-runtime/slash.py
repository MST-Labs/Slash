"""Slash local companion. Python 3.12+, standard library only."""
import datetime, hashlib, json, os, re, sqlite3, sys, uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import antpath, bundle, academy, learn, project, retrieve
from initial_work import complete, eligible, quality, describe, project_id, reset_checks

VERSION="3.0.1-preview"
HELP="""Use sanitized arguments only. Quote each multiword value. No secrets or transcripts.
antpath stats | antpath profile | antpath log file.log | antpath compare (owner stdin) | antpath plan QUERY | antpath locate TERMS | antpath meter ID (owner stdin) | academy antpath | --brief COMMAND\nroute QUERY | search QUERY | show ID [offset] | map [relative-files...] [--offset N] [--save] | resume QUERY
--brief begin GOAL ROLLBACK CRITERION... --focus FILE...
task GOAL CRITERION... | check NUMBER pass|fail|skipped|unsupported COMMAND OUTCOME
checks NUMBER STATUS COMMAND OUTCOME [NUMBER STATUS COMMAND OUTCOME ...] | antpath handoff
stage draft PROOF | improve CHANGE PROOF | finish DISPOSITION PROOF then append check groups as above
attempt CLASS METHOD OUTCOME | checkpoint NOTE | report
flow draft EVIDENCE | flow improve CHANGE EVIDENCE | flow blocked REASON | flow resolve EVIDENCE
flow review FRESH_INVOCATION_ID FINDINGS | flow finish DISPOSITION RECHECK
memory [--global] list [term] | export | delete ID | correct ID TEXT SOURCE | obsolete ID
memory [--global] add preference|knowledge|project|lesson TEXT SOURCE VERSION EVIDENCE [verified|uncertain|unverified]
Global writes require trailing --approved. Verified lessons require a finished, reviewed task.
archive (after checkpoint) | report archive | state export | state clear --approved (current project only)
Owner only: state legacy-export --approved (old path-only database, inspect privately)
learn propose LESSON_ID PHRASE TARGET_ID DIAGNOSIS | history | reject | promote REPORT_JSON approved | rollback approved
academy menu | inspect | check | submit | offline COMMAND | panel | lab | session pause|resume|stop | practice pause|resume|stop | evaluate | train one | train all | train weaknesses | train autonomous 2h | improve | rollback | solution KEY
academy curriculum [filter] | lesson ID LEVEL | train ID LEVEL | questions | answer LETTER LETTER | step | pause | resume | stop | progress | review | benchmark [suite|mock|results]
health NAME missing|expired|limited|unsupported|temporary|available|unknown EVIDENCE | health
All state is scoped to the current directory except explicit global memory and synthetic Academy 2.0 scores. Export prints JSON."""
SENSITIVE=re.compile(r"(?i)(?:api[_ -]?key|password|passwd|secret|access[_ -]?token|authorization|bearer|cookie|private key|://[^/\s]+@|sk-[\w-]{8}|gh[pousr]_|github_pat_|AKIA[A-Z0-9]{12}|[A-Za-z0-9_+-]{38,}\.[\w-]{10,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|[A-Z]:[\\/]+Users[\\/]|[\r\n\x00])")
ASSIGNMENT=re.compile(r"""(?i)(?:token|pwd|client[_ -]?key|credential|auth|connection[_ -]?string|session(?:[_ -]?id)?|key)["']?\s*[:=]""")
def validate(args,report=False):
    for i,s in enumerate(args):
        if not s.strip() or len(s)>2400 or SENSITIVE.search(s) or (
            not (report and i==2) and (ASSIGNMENT.search(s) or re.search(r"[\w+/=-]{40,}",s))):
            raise ValueError("Use short sanitized descriptions or relative evidence references")

def mode(s):
    if re.search(r"\b(?:do not|don['\u2019]t|never|no|without)\s+(?:any\s+)?(?:fix|repair|patch|implement|refactor|optimis|optimiz|apply|update|rewrite)",s,re.I):
        return "explain"
    if re.search(r"\b(?:diagnos(?:e|is)[- ]only|no (?:code|file|source) changes|without (?:making (?:any )?changes|touching (?:any )?files)|suggest (?:a |an )?(?:fix|solution))\b",s,re.I):
        return "explain"
    if re.search(r"\b(review|audit|inspect|assess|critique)\b",s,re.I):
        return "audit"
    if re.search(r"\b(?:do not|don['’]t|never|without|no)\s+(?:any\s+)?(?:writ|chang|modif|edit|sav|delet|creat|implement)|\bread[- ]only\b",s,re.I):
        return "explain"
    if re.search(r"\bplan[- ]only\b",s,re.I):
        return "plan"
    if re.match(r"\s*(resume|continue)\b",s,re.I):
        return "resume"
    if re.search(r"^\s*(?:please\s+)?(?:verify|test|validate|check|confirm|run tests)\b|\b(?:verification|testing|tests?|diagnosis|validation)[- ]only\b",s,re.I):
        return "verify"
    for m,pattern in [
        ("plan","plan|design|roadmap"),("explain","explain|why|what|how|read.only|no (?:changes|edits)|do not (?:modify|edit)"),
        ("research","research|compare|investigate|look up"),("resume","resume|continue"),
        ("learn","learn|train|practice"),("repair","fix|broken|bug|failure|repair|debug"),
        ("optimize","optimi[sz]e|speed|performance"),("verify","verify|test|validate|check")]:
        if re.search(r"\b(?:"+pattern+r")\b",s,re.I):
            return m
    return "develop"

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def matches(mem,query):
    tokens=set(learn.words(query))
    def score(row):
        return len(tokens.intersection(learn.words(row["text"]+" "+row["source"])))
    return sorted((dict(id=i,**v) for i,v in mem.items() if score(v) and v["status"]!="obsolete"),key=score,reverse=True)[:5]

def memory(a,s,shared,t):
    op,*args=a
    mem=s.get("memory",{})
    if op in ("list","export"):
        return matches(mem,args[0]) if args else mem
    if shared:
        if not args or args.pop()!="--approved":
            raise ValueError("Owner approval required")
    if op=="add":
        layer,text,source,version,evidence,*opt=args
        status,=opt or ["unverified"]
        if layer not in (("preference","knowledge") if shared else ("project","lesson")) or status not in ("verified","unverified","uncertain"):
            raise ValueError("Wrong layer or status")
        if status=="verified" and (len(evidence)<5 or (layer=="lesson" and not eligible(s.get("task")))):
            raise ValueError("Supply evidence and finish the reviewed task first")
        key=uuid.uuid4().hex[:16]
        row=dict(layer=layer,text=text,source=source,version=version,evidence=evidence,status=status,at=t,runtime=VERSION)
        if layer=="lesson" and status=="verified":
            row["task"]=s["task"]["id"]
        s.setdefault("memory",{})[key]=row
        return dict(id=key,**row)
    key=args[0]
    row=mem[key]
    if op=="delete":
        del mem[key]
    elif op=="correct":
        _,text,source=args
        row.update(text=text,source=source,status="unverified",evidence="",at=t)
    elif op=="obsolete":
        row.update(status="obsolete",at=t)
    else:
        raise ValueError("Unknown memory command")
    invalidate(s,key,op=="delete")
    return {"action":op,"id":key}

def invalidate(s,key,erase=False):
    s["rules"]=[r for r in s.get("rules",[]) if r["lesson"]!=key]
    if s.get("candidate",{}).get("rule",{}).get("lesson")==key:
        del s["candidate"]
    if erase:
        s["history"]=[h for h in s.get("history",[]) if key not in json.dumps(h)]

def dispatch(argv,s,root,shared=False,*,origin=None):
    cmd,*a=argv
    t=now()
    if cmd=="antpath":
        return antpath.command(a,s,root,mode)
    if cmd=="help":
        return HELP
    if cmd=="state":
        if a==["export"]:
            return s
        if a==["clear","--approved"]:
            s.clear()
            return {"cleared":"current project"}
        raise ValueError("Choose export or explicitly approve clearing project data")
    if cmd in ("search","route","resume"):
        query,=a
        m=mode(query)
        hits=learn.rank(query,s.get("rules",[]))
        if cmd=="search":
            return hits
        return dict(workflow=describe(s.get("task") if cmd=="resume" or m=="resume" else None),mode=m,read_only=m in ("plan","audit","explain","research"),expertise=hits,
                    records=matches(s.get("memory",{}),query),task=s.get("task") if cmd=="resume" or m=="resume" else None)
    if cmd=="show":
        row=retrieve.get(a[0]).copy()
        offset=int(a[1]) if len(a)>1 else 0
        ref=row.pop("reference","")
        if offset<0:
            raise ValueError("Negative offset")
        return dict(row,excerpt=ref[offset:offset+3500],next_offset=offset+3500 if len(ref)>offset+3500 else None)
    if cmd=="academy":
        return academy.run(a,s)
    if cmd=="map":
        save="--save" in a
        offset=0
        if "--offset" in a:
            i=a.index("--offset")
            offset=int(a[i+1])
            del a[i:i+2]
        focus=list(dict.fromkeys(x.replace("\\","/") for x in a if x!="--save"))
        if len(focus)>12:
            raise ValueError("Use up to twelve focus files")
        if offset<0 or (offset and focus):
            raise ValueError("Use a nonnegative offset without a focus file")
        data=project.inspect(root,origin["hashes"] if origin else s.get("baseline"),focus,
                             cache=s.get("analysis"),original_edges=origin["edges"] if origin else None)
        hashes=data.pop("baseline")
        if save:
            validate(hashes.keys())
            s["baseline"]=hashes
            s["analyzer"]=project.ANALYZER
            s["analysis"]={p:{k:v for k,v in x.items() if k not in ("used_by",)} for p,x in data["files"].items()}
        files=data.pop("files")
        data["total"]=len(files)
        data["sample"]={k:files[k] for k in (focus if focus else list(files)[offset:offset+25]) if k in files}
        data["next_offset"]=offset+25 if not focus and offset+25<len(files) else None
        data["decisions_and_issues"]=matches(s.get("memory",{}),"issue decision feature requirement architecture "+" ".join(focus))
        return data
    if cmd=="memory":
        return memory(a,s,shared,t)
    if cmd=="learn":
        if a and a[0] in ("propose","promote"):
            uid=a[1] if a[0]=="propose" else s["candidate"]["rule"]["lesson"]
            origin=s.get("memory",{}).get(uid,{}).get("task")
            if not any(t.get("id")==origin and eligible(t) for t in [s.get("task",{}),*s.get("archive",[])]):
                raise ValueError("Lesson requires reviewed completion evidence")
        return learn.run(a,s,t)
    if cmd=="health":
        if a:
            name,status,evidence=a
            if status not in "missing expired limited unsupported temporary available unknown".split():
                raise ValueError("Unknown status")
            s.setdefault("health",{})[name]=dict(status=status,evidence=evidence,at=t)
        return s.get("health",{})
    if cmd=="task":
        goal,first,*rest=a
        if s.get("task"):
            if not eligible(s["task"]):
                raise ValueError("Resume open task or checkpoint and archive explicitly")
            s.setdefault("archive",[]).append(s["task"])
        s.pop("opening",None)
        s["task"]=dict(id=uuid.uuid4().hex[:16],goal=goal,at=t,criteria=[dict(requirement=x,checks=[]) for x in [first,*rest]],attempts=[],checkpoints=[])
    if cmd=="archive":
        if not s["task"]["checkpoints"]:
            raise ValueError("Checkpoint first")
        s.pop("opening",None)
        s.setdefault("archive",[]).append(s.pop("task"))
        return {"archived":True}
    if cmd=="report" and a:
        return s.get("archive",[])
    task=s.get("task")
    if cmd=="stage":
        op=a[0]
        if op not in ("draft","improve","finish"):
            raise ValueError("This stage requires a separate workflow event")
        pos=2 if op=="draft" else 3
        # Preserve failed evidence. Never advance on a failed or partial batch.
        out=dispatch(["checks",*a[pos:]],s,root)
        if not complete(task) or len(a[pos:])!=4*len(task["criteria"]):
            out["stage_blocked"]="Checks recorded. Require one pass per criterion."
            return out
        return dispatch(["flow",*a[:pos]],s,root)
    if cmd=="checks":
        if not a or len(a)%4 or len(a)>48:
            raise ValueError("Provide up to twelve individual check records")
        seen=set()
        for i in range(0,len(a),4):
            number=int(a[i])
            if number in seen:
                raise ValueError("One record per criterion per batch")
            seen.add(number)
            out=dispatch(["check",*a[i:i+4]],s,root)
        return out
    if cmd=="flow" and not a:
        return describe(task)
    if cmd in ("quality","flow"):
        quality(a,task,s,t,root)
    elif cmd=="check":
        number,status,command,outcome=a
        if int(number)<1 or status not in ("pass","fail","skipped","unsupported"):
            raise ValueError("Invalid criterion or status")
        task["criteria"][int(number)-1]["checks"].append(dict(status=status,command=command,outcome=outcome,at=t))
        if task.get("quality",{}).get("stage")=="finished":
            task["quality"]["stage"]="recheck"
        if status!="pass":
            reset_checks(task)
            for uid,lesson in s.get("memory",{}).items():
                if lesson.get("task")==task["id"] and lesson["status"]=="verified":
                    lesson.update(status="uncertain",at=t)
                    invalidate(s,uid)
    elif cmd=="attempt":
        category,method,result=a
        attempts=task["attempts"]
        if len(attempts)>=3 or any(x["method"].casefold()==method.casefold() for x in attempts):
            raise ValueError("Stop retrying. Checkpoint and report blocker")
        attempts.append(dict(category=category,method=method,outcome=result,at=t))
        reset_checks(task)
    elif cmd=="checkpoint":
        note,=a
        task["checkpoints"].append(dict(note=note,at=t))
    elif cmd not in ("task","report"):
        raise ValueError("Unknown command")
    return dict(workflow=describe(task),task=task,all_recorded_checks_pass=complete(task),completion_eligible=eligible(task),
                evidence="Checks are caller-reported. A matching local hook receipt records tool completion only.")

def execute(argv,root=None,home=None,*,_hook=None):
    import scope3
    root=(root.resolve(strict=True) if root is not None else scope3.project_for(Path.cwd()))
    home=home or scope3.DATA
    brief=argv[:1]==["--brief"]
    if brief:
        argv=argv[1:]
    if argv[:1]==["quality"] and len(argv)>1:
        argv=["flow",*argv[1:]]
    if argv==["academy","antpath"]:
        import ant_bench
        return ant_bench.run()
    if _hook is None and argv[:1]==["academy"]:
        import academy2
        import author
        a=argv[1:]
        offline=a[:1]==["offline"]
        if offline:
            a=a[1:]
            if not a or a[0] in ("progress","review","menu"):
                return academy2.run(a,home)
        elif not a or a==["menu"]:
            return dict(commands=academy2.MENU,authored=author.run(["progress"],home),
                        offline="Use academy offline menu for separate automated benchmarks.")
        elif (a[0] in ("inspect","check","submit","evaluate","improve","rollback")
              or (a[0] in ("pause","stop","resume") and author.store(home,lambda s:s["job"]["status"]!="idle"))
              or a[:2] in (["train","one"],["train","all"],["train","weaknesses"],["train","autonomous"])
              or (a[0]=="solution" and a[1:] and a[1] in author.TOPICS)):
            return author.run(a,home)
        if a[:1] in (["session"],["practice"]):
            if a[1:] not in (["pause"],["resume"],["stop"]):
                raise ValueError("Choose pause, resume or stop")
            if a[0]=="session":
                return (academy2 if offline else author).run(a[1:],home)
            argv=["academy",a[1]]
        elif (not a or a[0] in ("menu","lab","panel","evaluate","improve","rollback","solution")
            or a[:2] in (["train","all"],["train","weaknesses"],["train","autonomous"])
            or (offline and a[0] in ("pause","resume","stop"))):
            return academy2.run(a,home)
    shared=argv[:2]==["memory","--global"]
    if shared:
        argv=["memory",*argv[2:]]
    key="global" if shared else project_id(root)
    legacy=home/(hashlib.sha256(os.path.normcase(str(root)).encode()).hexdigest()+".sqlite")
    recovering=argv[:2]==["state","legacy-export"]
    if recovering and argv!=["state","legacy-export","--approved"]:
        raise ValueError("Confirm the old project identity and explicitly approve export first")
    db=legacy if recovering else home/(key+".sqlite")
    if home.resolve()!=home or db.is_symlink() or (db.exists() and (project.linked(db) or db.stat().st_nlink!=1)):
        raise ValueError("Unsafe state path")
    cmd=argv[0]
    opening=bundle.opening(argv[1:],mode) if cmd=="begin" else None
    def result(state,argv=argv):
        cmd=argv[0]
        if _hook is not None:
            return _hook(state)
        if recovering:
            return state
        if state.get("analyzer")!=project.ANALYZER:
            state.pop("analysis",None)
        if cmd=="begin":
            goal,rollback,criteria,focus=opening
            if state.get("task") and not eligible(state["task"]):
                raise ValueError("Resume open task or checkpoint and archive explicitly")
            scan=result(state,["map",*focus,"--save"])
            if set(focus)!=set(scan["sample"]):
                raise ValueError("Focus is unavailable or skipped. Inspect map first.")
            routing=result(state,["route",goal])
            dispatch(["task",goal,*criteria],state,root)
            task=state["task"]
            task["focus"]=focus
            state["opening"]=dict(id=task["id"],hashes=state["baseline"],
                edges={name:x["dependencies"] for name,x in state["analysis"].items() if x.get("dependencies")})
            dispatch(["checkpoint",rollback],state,root)
            p=routing["antpath"]
            antpath.register(state,p)
            for k in ("group","graph","costs"):
                p.pop(k,None)
            routing.update(task={"id":task["id"]},map=scan,bundle=bundle.work(task))
            if brief:
                bundle.trim(routing)
            return routing
        if cmd=="archive":
            antpath.track(state,root,cmd,argv,mode)
        out=dispatch(argv,state,root,shared)
        if cmd in ("task","attempt","check","checks","stage","flow","quality") and len(argv)>1:
            selected=antpath.track(state,root,cmd,argv,mode)
            if selected:
                out["route"]=selected
                out["bundle"]=bundle.work(state["task"])
        if cmd in ("route","resume"):
            current=state.get("antpath",{}).get((state.get("task") or {}).get("id"))
            if current and (cmd=="resume" or out["mode"]=="resume"):
                name=current["route"]
                out["antpath"]=dict(route=name,path=antpath.routes(current["group"][0],current["indexed"])[name],
                                     stage=describe(state["task"])["stage"],resume=True)
            else:
                out["antpath"]=antpath.plan(state,root,out["mode"],bool(opening),len(opening[2]) if opening else 1)
        closing=(cmd in ("flow","stage") and argv[1:2]==["finish"] and out.get("completion_eligible"))
        if closing and state["task"].get("focus"):
            origin=state["opening"]
            if origin["id"]!=state["task"]["id"]:
                raise ValueError("Mismatched assignment baseline")
            out["map"]=dispatch(["map",*state["task"]["focus"],"--save"],state,root,origin=origin)
            if brief:
                antpath.reduce_output("map",out["map"])
        if brief and isinstance(out,dict):
            if cmd in ("flow","stage") and argv[1:2]==["improve"] and not out.get("stage_blocked"):
                out["handoff"]=bundle.handoff(state["task"])
            if cmd=="route":
                approved=execute(["memory","--global","list"],root,home)
                out["approved_memory"]=matches({k:v for k,v in approved.items() if v["status"]=="verified"},argv[1])
            if out.get("task") and out["task"].get("focus") and (closing or cmd in ("report","resume","route")):
                out["task"]=bundle.receipt(out["task"])
            else:
                antpath.reduce_output(cmd,out)
            if (state.get("task") or {}).get("focus") and cmd in ("stage","flow","resume","report") and out.get("task"):
                bundle.trim(out)
        if argv in (["academy","progress"],["academy","review"]):
            out["authored"]=author.run(argv[1:],home)
            out["python_lab"]=academy2.run(argv[1:],home)
        if cmd=="route":
            import learner
            words=set(re.findall("[a-z0-9]+",argv[1].lower()))
            import author as authored
            topics={"windows":{"bucket","timestamps","windowing"},"coverage":{"interval","intervals"},"stream":{"pagination","replay","stream"}}
            relevant=[k for k,tags in topics.items() if words.intersection(tags)]
            if relevant:
                saved=authored.store(home,lambda s:s["skills"])
                out["authored_examples"]=[k for k in relevant if saved.get(k,{}).get("verified")]
            keys=[k for k,v in learner.KEYWORDS.items() if words.intersection(v)]
            if keys:
                import academy2 as training
                scores=training.store(home,lambda s:s["skills"])
                out["academy_examples"]=[k for k in keys if training.verified(k,scores.get(k))]
        if not shared and cmd in ("route","resume","report") and isinstance(out,dict) and legacy.exists():
            out["legacy_warning"]="Older path-only state found. Not loaded. Owner recovery instructions in LEARNING.md."
        return out
    if _hook is not None and not db.is_file():
        raise ValueError("No matching tracked project. Use a conversational ID only for read-only work.")
    write=argv[:2]==["antpath","meter"] or _hook is not None or cmd in ("begin","task","check","checks","stage","attempt","checkpoint","archive","quality") or (
        cmd=="flow" and len(argv)>1 or cmd=="state" and argv[1]=="clear" or cmd=="map" and "--save" in argv or cmd=="memory" and argv[1] not in ("list","export") or
        cmd=="health" and len(argv)>1 or cmd=="learn" and argv[1]!="history" or
        cmd=="academy" and (argv[1:2] in [[x] for x in ("train","answer","step","pause","resume","stop")] or argv[1:]==["benchmark","mock"]))
    if write:
        validate(argv,argv[:2]==["learn","promote"])
        home.mkdir(parents=True,exist_ok=True)
    elif not db.exists() or db.stat().st_size==0:
        if recovering:
            raise ValueError("No previous state found")
        return result({})
    con=sqlite3.connect(db if write else db.as_uri()+"?mode=ro",uri=not write)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        if write:
            con.execute("PRAGMA secure_delete=ON")
            con.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, body TEXT)")
            con.execute("BEGIN IMMEDIATE")
        row=con.execute("SELECT body FROM state WHERE id=1").fetchone()
        s=json.loads(row[0]) if row else {}
        out=result(s)
        if write:
            body=json.dumps(s)
            if not row or body!=row[0]:
                con.execute("REPLACE INTO state VALUES (1,?)",(body,))
            con.commit()
        return out
    finally:
        con.close()

if __name__=="__main__":
    try:
        result=execute(sys.argv[1:] or ["help"])
        if isinstance(result,str):
            print(result)
        elif sys.argv[1:2]==["--brief"]:
            print(json.dumps(result,separators=(",",":")))
        else:
            print(json.dumps(result,indent=2))
    except (ValueError,TypeError,KeyError,IndexError,OSError,sqlite3.Error) as e:
        sys.exit("Slash: "+(str(e) if type(e)==ValueError and not str(e).startswith("invalid literal") else "Invalid input, missing record or unavailable storage. See help."))
