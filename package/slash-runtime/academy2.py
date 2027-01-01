"""Slash Academy 2.0. Shared synthetic-only records, bounded foreground jobs."""
import hashlib, json, os, re, secrets, sqlite3, subprocess, sys, time
from pathlib import Path
import learner, lab, workshop

ROOT=Path(__file__).resolve().parent
SPLITS=("development","heldout","regression","safety","recovery")
ACTIVE=("running","paused","pausing")
MENU=["panel","evaluate","train one","train all","train weaknesses","train autonomous 2h","improve",
      "progress","review","session pause","session resume","session stop","rollback","lab","solution KEY"]
FILES=("author.py","author_exam.py","author_grade.py","academy2.py","lab.py","guest.py","judge.py","examiner.py","learner.py","workshop.py","project_exam.py","panel.py")

# Separate score and rollback namespaces for incompatible exam suites.
SUITE=hashlib.sha256(b"".join(hashlib.sha256((ROOT/k).read_bytes()).digest()
                              for k in FILES if k!="panel.py" and not k.startswith("author"))).hexdigest()
DB_NAME="academy2-"+SUITE+".sqlite"
AUTHOR_DB="originals-"+hashlib.sha256(b"".join(hashlib.sha256((ROOT/k).read_bytes()).digest()
                              for k in FILES if k.startswith("author") or k in ("lab.py","guest.py","examiner.py"))).hexdigest()+".sqlite"

def integrity():
    if ROOT.name=="slash-runtime":
        manifest=json.loads((ROOT/"manifest.json").read_bytes())
        if manifest["status"]!="active":
            raise ValueError("Slash disabled")
        for name in (*FILES,"slash.py"):
            p=ROOT/name
            if p.resolve()!=p or hashlib.sha256(p.read_bytes()).hexdigest()!=manifest["hashes"]["slash-runtime/"+name]:
                raise ValueError("Academy installation changed")

def store(home,fn,write=False,namespace=None):
    namespace=namespace or DB_NAME
    path=home/namespace
    for p in (path,*(home/(namespace+s) for s in ("-wal","-shm","-journal"))):
        if p.resolve()!=p or p.is_symlink() or (p.exists() and (not p.is_file() or p.stat().st_nlink!=1)):
            raise ValueError("Unsafe Academy storage")
    empty={"skills":{},"history":[],"undo":[],"job":{"status":"idle"}}
    if not write and not path.exists():
        return fn(empty)
    if write:
        home.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path if write else path.as_uri()+"?mode=ro",uri=not write)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        if write:
            db.execute("CREATE TABLE IF NOT EXISTS academy(id INTEGER PRIMARY KEY,data TEXT)")
            db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT data FROM academy WHERE id=1").fetchone()
        state=json.loads(row[0]) if row else empty
        job=state["job"]
        if job["status"] in ACTIVE:
            if time.time()>=job["deadline"]:
                job.update(ended=job["deadline"],status="finished",current=None,reason="deadline")
            elif job["status"]!="paused" and time.time()>job["lease"]:
                job.update(ended=time.time(),status="blocked",current=None,reason="Expired worker. Start a new run.")
        result=fn(state)
        if write:
            db.execute("REPLACE INTO academy VALUES(1,?)",(json.dumps(state,allow_nan=False),))
            db.commit()
        return result
    finally:
        db.close()

def weak(s):
    return sorted((k for k in learner.TOPICS if k in s["skills"] and s["skills"][k]["score"]<40),
                  key=lambda k:s["skills"][k]["score"])

def unlocked(s,key):
    return key not in workshop.LEVEL or all(
        verified(k,s["skills"].get(k)) for k,level in workshop.LEVEL.items() if level<workshop.LEVEL[key])

def summary(s):
    return dict(suite=SUITE,project_levels={k:dict(level=l,unlocked=unlocked(s,k),
                mastered=verified(k,s["skills"].get(k))) for k,l in workshop.LEVEL.items() if k in learner.TOPICS},
                recent_repairs=[dict(key=r["key"],trace=r["trace"],promoted=r["promoted"])
                                for r in s["history"] if r.get("trace")][-3:],job=s["job"],skills=s["skills"],weakest_first=weak(s),
                untested=[k for k in learner.TOPICS if k not in s["skills"]],
                passed=sum(v["score"] for v in s["skills"].values()),tested=40*len(s["skills"]),
                rollback_depth=len(s["undo"]),scope="Synthetic Python tasks only. No model calls.")

def grade(request):
    integrity()
    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","USERPROFILE","LOCALAPPDATA","TEMP","TMP")}
    child=subprocess.run([sys.executable,"-I","-B",str(ROOT/"judge.py")],cwd=ROOT,
                         input=json.dumps(request),text=True,capture_output=True,env=env,timeout=85,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if child.returncode:
        raise ValueError("Isolated grading failed. Check academy lab.")
    return json.loads(child.stdout)

def validate_project(q,r):
    key=q["key"]
    level=workshop.LEVEL[key]
    trace=r["trace"]
    if (r["level"]!=level or r["modules"]!=list(workshop.FILES)
        or not re.fullmatch("[0-9a-f]{8}",r["variant"]) or len(trace)>level
        or type(r["tried"])!=int or not 0<=r["tried"]<=1+level*(2*level+1)
        or (not q["train"] and (trace or r["tried"])) or (q["train"] and not r["tried"])):
        raise ValueError("Invalid project proof")
    expected=[learner.identity(json.dumps(workshop.generate(key,n,r["variant"]),sort_keys=True))
              for n in (q["base"],r["selected"])]
    if r.get("executed_hashes")!=expected:
        raise ValueError("Changed project source")
    i=q["base"]
    previous=None
    for t in trace:
        signal=workshop.SIGNALS.index(t["failure"])
        if (t["source"]!=i or (t["target"],signal) not in workshop.patches(key,i,[signal])
            or not 0<=t["before"]<t["after"]<=8 or previous not in (None,t["before"])
            or not 1<=t["alternatives"]<=2*level):
            raise ValueError("Invalid repair evidence")
        i=t["target"]
        previous=t["after"]
    if i!=r["selected"] or r["tried"]<sum(t["alternatives"] for t in trace)+int(q["train"]):
        raise ValueError("Missing repair evidence")

def accept(s,q,r):
    sources=learner.programs(q["key"])
    i,j=q["base"],r["selected"]
    project=q["key"] in workshop.LEVEL
    if project:
        validate_project(q,r)
    if (any(r[k]!=v or type(r[k])!=type(v) for k,v in q.items())
        or type(j)!=int or not 0<=j<len(sources) or (not q["train"] and i!=j)
        or r["hashes"]!=[learner.identity(sources[n]) for n in (i,j)]
        or (not project and r["tried"]!=(len(sources) if q["train"] else 0)) or set(r["groups"])!=set(SPLITS)):
        raise ValueError("Unbound exam")
    before=after=lost=0
    for n,a,b,l in r["groups"].values():
        if (any(type(x)!=int for x in (n,a,b,l)) or n!=8 or not 0<=a<=8 or not 0<=b<=8
            or not max(0,a-b)<=l<=min(a,8-b) or (i==j and (a!=b or l))):
            raise ValueError("Invalid exam counts")
        before+=a
        after+=b
        lost+=l
    key=q["key"]
    previous=s["skills"].get(key)
    if i!=(previous or {}).get("id",0):
        raise ValueError("Stale baseline")
    promote=q["train"] and after==40 and not lost and r["groups"]["heldout"][2]>r["groups"]["heldout"][1]
    baseline=dict(suite=SUITE,id=i,score=before,sha256=r["hashes"][0],initial=(previous or {}).get("initial",before))
    if project and promote:
        if not unlocked(s,key) or r["trace"][-1]["after"]!=8:
            raise ValueError("Unverified project prerequisite or incomplete public tests")
    if promote:
        s["undo"]=(s["undo"]+[[key,baseline]])[-100:]
        baseline=dict(baseline,id=j,score=after,sha256=r["hashes"][1])
    s["skills"][key]=baseline
    s["history"]=(s["history"]+[dict(r,session=s.get("job",{}).get("id"),promoted=promote,at=int(time.time()),before=before,after=after)])[-200:]

def begin(s,mode,seconds):
    if s["job"]["status"] in ACTIVE:
        raise ValueError("Session active. Use progress, resume or stop.")
    now=time.time()
    s["job"]=dict(id=secrets.token_hex(8),mode=mode,status="running",started=now,
                  lease=now+100,deadline=now+seconds,done=0,attempted=[],current=None,
                  refresh=list(learner.TOPICS) if mode=="autonomous" or (len(s["skills"])==len(learner.TOPICS) and not weak(s)) else [])
    return s["job"]["id"]

def next_unit(s):
    job=s["job"]
    mode=job["mode"]
    tried=job["attempted"]
    if mode in ("evaluate","all"):
        return next(((k,mode=="all") for k in learner.TOPICS if k not in tried and (mode=="evaluate" or unlocked(s,k))),None)
    if job["refresh"]:
        return job["refresh"][0],False
    for k in learner.TOPICS:
        if k not in s["skills"]:
            return k,False
    limit=3 if mode=="autonomous" else 1
    return next(((k,True) for k in weak(s) if tried.count(k)<limit and unlocked(s,k)),None)

def drive(home,run_id):
    def reserve(s):
        job=s["job"]
        if job.get("id")!=run_id or job["status"]!="running" or job["current"]:
            return
        unit=next_unit(s)
        if time.time()>=job["deadline"] or not unit:
            job.update(ended=time.time(),status="finished",reason="deadline" if unit else "schedule exhausted")
            return
        k,train=unit
        old=s["skills"].get(k)
        if old and learner.identity(learner.programs(k)[old["id"]])!=old["sha256"]:
            job.update(ended=time.time(),status="blocked",reason="Program library changed")
            return
        q=dict(key=k,base=(old or {}).get("id",0),nonce=secrets.token_hex(16),train=train)
        if k in workshop.LEVEL:
            prior=next((x for x,l in workshop.LEVEL.items() if l==workshop.LEVEL[k]-1),None)
            q["hint"]=s["skills"][prior]["id"] if train and prior else None
        job["lease"]=time.time()+100
        job["current"]=q
        return q
    def commit(s):
        job=s["job"]
        if job.get("id")!=run_id or job.get("current")!=q or job["status"] not in ("running","pausing"):
            return False
        if time.time()>=job["deadline"]:
            job.update(ended=time.time(),status="finished",reason="deadline, late exam discarded",current=None)
            return False
        accept(s,q,r)
        job["current"]=None
        job["done"]+=1
        if not q["train"] and job["refresh"]:
            job["refresh"].pop(0)
        if q["train"] or job["mode"]=="evaluate":
            job["attempted"].append(q["key"])
        if job["status"]=="pausing":
            job["status"]="paused"
            return False
        return True
    def block(s):
        job=s["job"]
        if job.get("id")==run_id and job["status"] in ACTIVE:
            job.update(ended=time.time(),status="blocked",reason="Grading interrupted or invalid. Check academy lab.",current=None)
    try:
        while (q:=store(home,reserve,True)):
            start=time.monotonic()
            r=grade(q)
            r["elapsed_ms"]=round((time.monotonic()-start)*1000)
            if not store(home,commit,True):
                break
    except (Exception,KeyboardInterrupt) as e:
        store(home,block,True)
        raise ValueError("Academy blocked. Check academy lab. "+type(e).__name__) from None
    return store(home,summary)

def control(s,action):
    j=s["job"]
    if action=="rollback" and j["status"] not in ACTIVE and s["undo"]:
        k,old=s["undo"].pop()
        s["skills"][k]=old
        s["history"]=(s["history"]+[dict(rollback=k,at=int(time.time()))])[-200:]
    elif action=="stop" and j["status"] in ACTIVE:
        j.update(ended=time.time(),status="stopped",current=None)
    elif action=="pause" and j["status"]=="running":
        j["status"]="pausing" if j["current"] else "paused"
    elif action=="resume" and j["status"]=="paused":
        j["lease"]=time.time()+100
        j["status"]="running"
        return j["id"]
    else:
        raise ValueError("Action unavailable for this session")
    return summary(s)

def verified(k,item):
    if not item or item.get("suite")!=SUITE or item.get("score")!=40:
        return False
    i=item.get("id")
    sources=learner.programs(k)
    return type(i)==int and 0<i<len(sources) and learner.identity(sources[i])==item.get("sha256")

def run(args,home):
    if args in ([],["menu"]):
        return dict(commands=MENU,topics=learner.TOPICS,progress=store(home,summary))
    if args==["lab"]:
        integrity()
        try:
            return lab.probe()
        except lab.Blocked as e:
            raise ValueError(str(e)) from None
    if args==["panel"]:
        integrity()
        import panel
        return panel.open_panel(home)
    if args in (["progress"],["review"]):
        return store(home,lambda s:dict(summary(s),**({"history":s["history"]} if args==["review"] else {})))
    if len(args)==2 and args[0]=="solution":
        k=args[1]
        item=store(home,lambda s:s["skills"].get(k))
        if not verified(k,item):
            raise ValueError("No current passing recipe")
        src=learner.programs(k)[item["id"]]
        if learner.identity(src)!=item["sha256"]:
            raise ValueError("Changed recipe")
        if k in workshop.LEVEL:
            return dict(topic=learner.TOPICS[k],contract=workshop.CONTRACT,example=json.loads(src),**item)
        from examiner import CASES
        return dict(topic=learner.TOPICS[k],contract=CASES[k],example=src,**item)
    if len(args)==1 and args[0] in ("stop","pause","resume","rollback"):
        result=store(home,lambda s:control(s,args[0]),True)
        return drive(home,result) if args==["resume"] else result
    seconds=7200
    if args in (["train","all"],["train","weaknesses"],["improve"],["evaluate"]):
        mode=args[-1]
    elif len(args)==3 and args[:2]==["train","autonomous"] and re.fullmatch("[1-9][0-9]{0,2}[mh]",args[2]):
        mode="autonomous"
        seconds=int(args[2][:-1])*(60 if args[2][-1]=="m" else 3600)
        if seconds>7200:
            raise ValueError("Maximum duration 2h")
    else:
        raise ValueError("See academy menu")
    integrity()
    return drive(home,store(home,lambda s:begin(s,mode,seconds),True))
