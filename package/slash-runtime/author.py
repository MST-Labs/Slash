"""Session-only Slash authorship. Local tools never ask a model to generate a patch."""
from pathlib import Path
import hashlib,json,os,re,secrets,subprocess,sys,time
import academy2 as engine
from author_exam import CONTRACT, SPLITS
from author_grade import fingerprint

TOPICS=tuple(CONTRACT)
BLOCK="Use /slash:academy authorize included-only after verifying Claude Usage Credits and Fast mode are off."
def billing_guard(exe):
    reject=("ANTHROPIC_API_KEY","ANTHROPIC_AUTH_TOKEN","ANTHROPIC_BASE_URL",
            "CLAUDE_CODE_OAUTH_TOKEN","CLAUDE_CODE_USE_BEDROCK","CLAUDE_CODE_USE_VERTEX",
            "CLAUDE_CODE_USE_FOUNDRY","CLAUDE_CODE_USE_GCP","CLAUDE_CODE_USE_GATEWAY")
    import scope3
    root=scope3.project_for(Path.cwd())
    scopes={scope3.GLOBAL/"settings.json"}
    for parent in (Path.cwd().resolve(),*Path.cwd().resolve().parents):
        if parent.is_relative_to(root):
            scopes.update(parent/".claude"/name for name in ("settings.json","settings.local.json"))
    if os.environ.get("CLAUDE_CONFIG_DIR") or any(os.environ.get(k) for k in reject):
        raise ValueError("Authentication override. Academy stopped.")
    for settings in scopes:
        if not settings.exists():continue
        if settings.resolve()!=settings or settings.is_symlink() or settings.is_junction() or not settings.is_file() or settings.stat().st_nlink!=1:
            raise ValueError("Unverified settings. Academy stopped.")
        cfg=json.loads(settings.read_text("utf-8-sig"))
        if cfg.get("apiKeyHelper") or cfg.get("fastMode") or any(cfg.get("env",{}).get(k) for k in reject):
            raise ValueError("Authentication override. Academy stopped.")
    result=subprocess.run([str(exe),"auth","status","--json"],capture_output=True,timeout=12)
    if result.returncode:
        raise ValueError("Claude subscription status unavailable.")
    data=json.loads(result.stdout)
    if not (data.get("loggedIn") is True and data.get("authMethod")=="claude.ai"
            and data.get("apiProvider")=="firstParty" and data.get("subscriptionType") in ("pro","max","ultra")):
        raise ValueError("Included personal Claude plan required.")

def stamp(value):
    return hashlib.sha256(value.encode()).hexdigest()

def session():
    folder=Path(os.environ.get("MST_SLASH_SESSION",""))
    if not folder.is_absolute() or folder.resolve()!=folder or not (folder/"included").is_file():
        raise ValueError(BLOCK)
    sid=(folder/"included").read_text().strip()
    if not re.fullmatch("[a-f0-9]{64}",sid):
        raise ValueError(BLOCK)
    current=os.environ.get("CLAUDE_CODE_SESSION_ID")
    if current and stamp(current)!=sid:
        raise ValueError("Different Claude session")
    return folder,sid

def store(home,fn,write=False):
    return engine.store(home/"authored",fn,write,namespace=engine.AUTHOR_DB)

def starter(k,seed):
    # Produce only broken starting points. No fix IDs or repair candidates exist.
    if k=="windows":
        source="""def solve(x):
    totals = {}
    for ts, delta in x['events']:
        slot = str(int(ts / x['size']))
        totals[slot] = """+("delta" if seed%2 else "totals.get(slot, 0) + delta")+"""
    return totals
"""
        # Compose independent boundary, ordering and accumulator mutations.
        shift=(seed//2)%7-3
        return source.replace("ts /",f"(ts + {shift}) /").replace("for ts, delta in x['events']:",
               "for ts, delta in x['events']"+("[:-1]" if seed%16>=8 else "")+":")
    if k=="coverage":
        source="""def solve(x):
    out = []
    for a,b in sorted(x['ranges']):
        if out and a < out[-1][1]:
            out[-1][1] = b
        else:
            out.append([a,b])
    return out
""".replace("a < out", "a <= out" if seed%2 else "a < out")
        return source.replace("= b\n",f"= b - {(seed//2)%5}\n").replace("sorted(x['ranges'])",
                "sorted(x['ranges'], reverse=True)" if seed%4>=2 else "sorted(x['ranges'])")
    source="""def solve(x):
    page = fetch(0)
    if page['status'] != 200:
        finish(False)
        return {'status':503, 'count':0, 'total':0}
    total = 0
    for key, amount in page['events']:
        save(key,amount)
        total += amount
    finish(True)
    return {'status':200, 'count':len(page['events']), 'total':total}
"""

    return source.replace("total = 0",f"total = {seed%13}").replace(
        "save(key,amount)", "save(key.lower(),amount)" if seed%2 else "save(key,amount)").replace(
        "page = fetch(0)", "page = fetch(0)\n    if page['status'] == 503:\n        page = fetch(0)" if seed%4>=2 else "page = fetch(0)")

def summary(s):
    j=s["job"]
    return dict(track="Slash-written Python",job={k:j[k] for k in
                ("id","mode","status","deadline","key","attempts","done","reason") if k in j},
                scores={k:{field:v[field] for field in ("passed","sha256","at","attempts","verified")} for k,v in s["skills"].items()},
                rollback_depth=len(s["undo"]),topics=list(TOPICS))

def order(s,mode):
    last={r["key"]:i for i,r in enumerate(s["history"]) if r.get("mode") in ("submit","check")}
    def priority(k):
        v=s["skills"].get(k)
        if not v:
            return (0,0,-1)
        return (2 if v["verified"] else 1,v["passed"],last.get(k,-1))
    if mode=="evaluate":
        return [k for k in TOPICS if k in s["skills"] and s["skills"][k].get("source")]
    if mode=="all":
        return list(TOPICS)
    keys=sorted(TOPICS,key=priority)
    weak=[k for k in keys if not s["skills"].get(k,{}).get("verified")]
    return keys[:1] if mode=="one" else weak or keys[:1]

def advance(s):
    j=s["job"]
    if not j["queue"]:
        j.update(status="finished",reason="schedule exhausted")
        j.pop("key",None)
        return
    k=j["queue"].pop(0)
    seed=secrets.randbits(48)
    j.update(key=k,seed=seed,receipt=None,token=secrets.token_hex(12),attempts=0,baseline=starter(k,seed),
             draft=None,inspection=None,checked=None)

def begin(s,mode,seconds,sid):
    if s["job"]["status"] in engine.ACTIVE:
        raise ValueError("An authored session is active. Check progress or stop it.")
    deadline=time.time()+seconds
    s["job"]=dict(id=secrets.token_hex(12),mode=mode,queue=order(s,mode),owner=sid,done=0,
                  status="running",deadline=deadline,lease=deadline+1)
    advance(s)

def file_for(folder,j):
    return folder/("submission-"+j["token"]+".txt")

def capture(data,folder,home):
    if (data.get("agent_type")!="slash" or data.get("agent_id") or not data.get("tool_use_id")
        or data.get("hook_event_name")!="PostToolUse" or data.get("tool_name")!="Write"
        or not (folder/"included").is_file()):
        return False
    item=data.get("tool_input",{})
    sid=stamp(data["session_id"])
    if (folder/"included").read_text().strip()!=sid:
        return False
    path=Path(item.get("file_path",""))
    if path.parent!=folder or not path.name.startswith("submission-"):
        return False
    def save(s):
        j=s["job"]
        if (j["status"]!="running" or j.get("owner")!=sid or j.get("inspection") is None
            or path!=file_for(folder,j) or path.resolve()!=path or not path.is_file()
            or path.stat().st_nlink!=1 or path.stat().st_size>5000):
            return False
        src=path.read_text("utf-8-sig")
        if (src!=item.get("content","").replace("\r\n","\n") or not src.isascii()
            or not 1<=len(src)<4096 or not re.match(r"# Diagnosis: [^\n]{12,240}\n",src)
            or src==j["baseline"]):
            return False
        j.update(draft=src,checked=None,receipt=stamp(data["tool_use_id"]))
        return True
    return store(home,save,True)

def grade(request):
    engine.integrity()
    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","USERPROFILE","LOCALAPPDATA","TEMP","TMP")}
    try:
        p=subprocess.run([sys.executable,"-I","-B",str(engine.ROOT/"author_grade.py")],
                         input=json.dumps(request),text=True,capture_output=True,timeout=125,
                         cwd=engine.ROOT,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired:
        raise ValueError("Isolated checker timed out. No credit.") from None
    if p.returncode:
        raise ValueError("Isolated checker unavailable or resource limit reached. No credit.")
    return json.loads(p.stdout)

def accepted(r):
    groups=r.get("groups",{})
    return (r["public"]==8 and not r["failures"] and set(groups)==set(SPLITS[1:])
            and all(len(row)==3 and all(type(n)==int and 0<=n<=8 for n in row)
                    and row[1:]==[8,0] for row in groups.values()) and groups["heldout"][0]<8)

def step(home,action,folder,sid):
    j,prior=store(home,lambda s:(s["job"],s["skills"].get(s["job"].get("key"))))
    if j["status"]=="finished":
        return store(home,summary)
    if j["status"]!="running" or j["owner"]!=sid:
        raise ValueError("No matching active Slash session")
    k=j["key"]
    if j["mode"]=="evaluate":
        if action!="inspect":
            raise ValueError("Evaluation is read-only for solutions")
        action="evaluate"
        source=prior["source"]
        if fingerprint(source)!=prior["sha256"]:
            raise ValueError("Stored solution changed")
    elif action=="inspect":
        source=j["baseline"]
    else:
        source=j["draft"]
        path=file_for(folder,j)
        if (j["inspection"] is None or not source or path.resolve()!=path or path.stat().st_nlink!=1
            or path.stat().st_size>5000 or path.read_text("utf-8-sig")!=source):
            raise ValueError("Missing or changed Slash Write receipt. Rewrite using Write.")
        if action=="submit" and j["checked"]!=fingerprint(source):
            raise ValueError("Pass public checks on this exact draft first")
    nonce=secrets.token_hex(16)
    r=grade(dict(key=k,seed=j["seed"],baseline=j["baseline"],source=source,mode=action,nonce=nonce))
    if (r["nonce"],r["sha256"],r["baseline"],r["key"],r["mode"])!=(nonce,fingerprint(source),fingerprint(j["baseline"]),k,action):
        raise ValueError("Stale grade")
    def apply(s):
        current=s["job"]
        if action in ("check","submit") and (path.resolve()!=path or path.stat().st_nlink!=1
            or path.stat().st_size>5000 or path.read_text("utf-8-sig")!=source):
            raise ValueError("Submission changed during grading.")
        if current!=j or current["status"]!="running" or time.time()>=current["deadline"]:
            raise ValueError("Job changed. Grade discarded.")
        result=dict(key=k,public=r["public"],failures=r["failures"],sha256=r["sha256"])
        if action=="inspect":
            if r["public"]==8:
                raise ValueError("Could not reproduce a defect")
            current["inspection"]=r["public"]
            return dict(result,contract=CONTRACT[k],starter=source,draft_path=str(file_for(folder,j)),
                        repro="Second line # Repro: followed by a NEW JSON input proving the bug. Use 1-16 rows. "+
                              {"windows":"Keys events, size.","coverage":"Key ranges.",
                               "stream":"Keys rows, page, fault (0-5 failures), fault_at (page-aligned offset)."}[k],
                        remaining=3-j["attempts"])
        if action=="check" and r["public"]==8 and not r["failures"] and r.get("regression_proved") is True:
            current["checked"]=r["sha256"]
            return dict(result,next="submit")
        passed=accepted(r) and (action=="evaluate" or (action=="submit" and r.get("regression_proved") is True))
        current["attempts"]+=1
        score=r["public"]+sum(row[1] for row in r.get("groups",{}).values())
        record=dict(key=k,sha256=r["sha256"],at=int(time.time()),passed=score,
                    attempts=current["attempts"],verified=passed,mode=action)
        history=dict(record,regression_proved=r.get("regression_proved"),groups=r.get("groups",{}),before=j.get("inspection"),session=j["id"],
                     write_receipt=j.get("receipt") if action!="evaluate" else None)
        s["history"]=(s["history"]+[history])[-100:]
        if action=="evaluate":
            s["skills"][k].update(verified=passed,passed=score,at=record["at"])
        elif passed and prior and prior.get("verified"):
            # Full marks are a tie. Record the trial without replacing an accepted version.
            result["retained_previous"]=True
        elif passed:
            s["undo"]=(s["undo"]+[[k,prior]])[-30:]
            s["skills"][k]=dict(record,source=source,lesson=source.splitlines()[0][13:],
                                receipt=j["receipt"])
        elif not prior or not prior.get("source"):
            s["skills"][k]=record
        if passed or action=="evaluate" or current["attempts"]>=3:
            current["done"]+=1
            advance(s)
            result["next"]="inspect" if current["status"]=="running" else "finished"
        else:
            current.update(checked=None,draft=None)
            result.update(next="rewrite",remaining=3-current["attempts"])
        return dict(result,verified=passed,groups=r.get("groups",{}),score=score)
    return store(home,apply,True)

def run(args,home):
    if args in (["progress"],["review"]):
        return store(home,lambda s:dict(summary(s),**({"history":s["history"]} if args==["review"] else {})))
    if len(args)==2 and args[0]=="solution":
        v=store(home,lambda s:s["skills"].get(args[1]))
        if not v or not v["verified"] or fingerprint(v["source"])!=v["sha256"]:
            raise ValueError("No verified original solution")
        return dict(contract=CONTRACT[args[1]],source=v["source"],sha256=v["sha256"])
    if args in (["pause"],["stop"],["rollback"]):
        def control(s):
            j=s["job"]
            if args==["rollback"] and s["undo"] and j["status"] not in engine.ACTIVE:
                k,old=s["undo"].pop()
                if old:
                    s["skills"][k]=old
                else:
                    s["skills"].pop(k,None)
                s["history"]=(s["history"]+[dict(rollback=k,at=int(time.time()))])[-100:]
            elif args==["pause"] and j["status"]=="running":
                j["status"]="paused"
            elif args==["stop"] and j["status"] in engine.ACTIVE:
                j.update(status="stopped",draft=None)
            else:
                raise ValueError("Action unavailable")
            return summary(s)
        return store(home,control,True)
    folder,sid=session()
    engine.integrity()
    if args==["resume"]:
        def resume(s):
            if s["job"]["status"]!="paused" or s["job"]["owner"]!=sid:
                raise ValueError("Resume in the originating Slash session")
            s["job"]["status"]="running"
        store(home,resume,True)
    elif args in (["inspect"],["check"],["submit"]):
        return step(home,args[0],folder,sid)
    else:
        seconds=7200
        if args in (["train","one"],["train","all"],["train","weaknesses"],["improve"],["evaluate"]):
            mode=args[-1]
        elif len(args)==3 and args[:2]==["train","autonomous"] and re.fullmatch("[1-9][0-9]{0,2}[mh]",args[2]):
            seconds=int(args[2][:-1])*(60 if args[2][-1]=="m" else 3600)
            if seconds>7200:
                raise ValueError("Maximum duration 2h")
            mode="autonomous"
        else:
            raise ValueError("Unknown authored command")
        store(home,lambda s:begin(s,mode,seconds,sid),True)
    return step(home,"inspect",folder,sid)
