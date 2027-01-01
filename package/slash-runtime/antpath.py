"""Project-scoped advisory routing. No provider, shell or model configuration writes."""
import hashlib, json, math, os, re, sys, time
from pathlib import Path
import project
from initial_work import eligible, describe, digest

COUNTERS=("input_tokens","output_tokens","cache_read_input_tokens","cache_creation_input_tokens")
PHASES=("initial","improvement","review","resolution")
STEPS={
 "evidence":("Read supplied evidence","scope and gaps","request missing evidence"),
 "symbols":("antpath locate + targeted Read","definitions and callers","broaden local search"),
 "impact":("map focus + targeted Read","dependency closure and affected tests","inspect unresolved edges"),
 "sources":("primary references","dated evidence","disclose uncertainty"),
 "lab":("Academy isolated examiner","graded artifact","pause on unavailable isolation"),
 "analyze":("local parsers and calculations","constraints and acceptance criteria","reproduce failure"),
 "answer":("read only synthesis","provisional answer","flag unknowns"),
 "change":("authorized edits","minimal diff and rollback","preserve owner edits"),
 "target":("focused tests","reproduction and regression evidence","diagnose before retry"),
 "verify":("all required checks","criterion evidence","block on missing proof"),
 "improve":("self critique and verify","verified improvements","repair and recheck"),
 "review":("one fresh slash-critic","independent receipt and findings","record incomplete"),
 "resolve":("evaluate findings and retest","fresh evidence for every criterion","block on regression"),
 "deliver":("completion gate","results and limitations","resume existing assignment")}
READ_ONLY={"explain","plan","audit","research"}
def routes(kind,indexed):
    starts={"research":["sources"],"explain":["evidence"],"learn":["lab"],
            "audit":["impact"],"plan":["symbols"],"verify":["impact"]}.get(kind,(["symbols","impact"] if indexed else ["symbols"]))
    middle=["answer"] if kind in READ_ONLY else ["target"] if kind in ("verify","learn") else ["change","target"]
    return {start:[start,"analyze",*middle,"verify","improve","review","resolve","deliver"] for start in starts}

def graph(paths):
    nodes={}
    for path in paths.values():
        prev="request"
        for name in path:
            tool,out,recover=STEPS[name]
            node=nodes.setdefault(name,dict(after_any=[],tool=tool,output=out,recover=recover))
            if prev not in node["after_any"]:
                node["after_any"].append(prev)
            prev=name
    return nodes

def stamp(root,s):
    here=Path(__file__).resolve().parent
    inputs=[]
    for p in (here/"manifest.json",here/"antpath.py",here/"project.py",root/"AGENTS.md",root/"CLAUDE.md",
              __import__("scope3").GLOBAL/"CLAUDE.md",here/"native.py",here/"scope3.py",here/"engine3.py"):
        if p.is_file() and not project.linked(p):
            if p.stat().st_size>2000000:
                return None
            inputs.append(hashlib.sha256(p.read_bytes()).hexdigest())
        else:
            inputs.append(None)
    topology=sorted((name,v.get("dependencies",[]),v.get("interfaces",[])) for name,v in s.get("analysis",{}).items())
    return digest(json.dumps([inputs,topology,s.get("health"),s.get("rules"),sys.version],sort_keys=True))

def model_info():
    def label(key):
        v=os.getenv(key,"")
        return v if re.fullmatch(r"[a-zA-Z0-9._-]{1,80}",v) else None
    return label("ANTHROPIC_MODEL"),label("CLAUDE_CODE_EFFORT_LEVEL")

def estimates(paths,records,now):
    costs={}
    for name in paths:
        sample=[r for r in records if r["route"]==name]
        weights=[2**(-max(0,now-r["start"])/2592000) for r in sample]
        n=sum(weights)
        def avg(field,prior):
            return (3*prior+sum(w*r[field] for w,r in zip(weights,sample)))/(3+n)
        c,p,t,retries,regress=[avg(k,v) for k,v in (("tokens",4000),("verified",.75),("seconds",60),("retries",0),("regressions",0))]
        score=c/max(p,.01)*(1+.2*retries+.5*regress+1/math.sqrt(1+n))
        costs[name]=dict(C=round(c,2),P=round(p,4),T=round(t,1),R=[round(retries,2),round(regress,2)],
                         n=len(sample),effective=round(n,3),score=score)
    return costs

def probabilities(paths,costs,records,params):
    """The first edge branches. Remaining edges are mandatory with probability one."""
    alpha,beta,rho,explore=params
    tau=dict.fromkeys(paths,1.)
    for r in sorted(records,key=lambda x:x["start"]):
        k=r["route"]
        if k not in paths:
            continue
        reward=min(3,4000/max(1,r["tokens"])) if r["verified"] else 0
        tau[k]=max(.05,min(6,(1-rho)*tau[k]+reward))
    weights={k:tau[k]**alpha*(1/max(costs[k]["score"],.01))**beta for k in paths}
    return {k:(1-explore)*w/sum(weights.values())+explore/len(paths) for k,w in weights.items()}

def rows(s):
    for task in [*s.get("archive",[]),s.get("task") or {}]:
        d=s.get("antpath",{}).get(task.get("id"))
        if not d:
            continue
        usage=d.get("usage")
        end=d.get("end",time.time())
        yield dict({k:v for k,v in d.items() if k not in ("seen","recent","session","end")},
            id=task["id"],stage=describe(task)["stage"],seconds=round(max(0,end-d["start"]),3),
            eligible=eligible(task),verified=bool(eligible(task) and usage and usage["accepted"]),
            retries=len(task["attempts"]),tokens=sum(sum(x.values()) for x in usage["phases"].values()) if usage else None)

def aggregate(items):
    count=sum(r["verified"] for r in items)
    total=sum(r["tokens"] for r in items) if items and all(r["tokens"] is not None for r in items) else None
    return dict(assignments=len(items),verified=count,unknown=sum(r["tokens"] is None for r in items),
                total_tokens=total,tokens_per_verified_success=total/count if count and total else None)

def plan(s,root,kind,full=False,size=1):
    paths=routes(kind,bool(s.get("analysis")))
    model,effort=model_info()
    context=stamp(root,s)
    group=[kind,min(size,4),context,model,effort]
    sample=[r for r in rows(s) if context and model and effort and r["group"]==group and r["tokens"]
            and r["usage"]["model"]==model and r["usage"]["effort"]==effort]
    costs=estimates(paths,sample,time.time())
    choice=next(iter(paths))
    # Preserve the local default until comparable observations support another route.
    # Avoid a permanently cold alternative. A map is already required for broad changes.
    if "impact" in paths and size>=3:
        choice="impact"
    if all(c["effective"]>=5 for c in costs.values()):
        qualified=[k for k in paths if costs[k]["P"]>=costs[choice]["P"] and costs[k]["R"][1]<=costs[choice]["R"][1]
                   and costs[k]["C"]<=costs[choice]["C"]]
        choice=min(qualified,key=lambda k:costs[k]["score"])
    result=dict(route=choice,path=paths[choice],aco="Academy only",model=model,effort=effort,
                router="Slash native advisory; actual host model unchanged")
    if full:
        result.update(group=group,graph=graph(paths),costs=costs)
    return result

def register(s,p):
    task=s["task"]
    s.setdefault("antpath",{})[task["id"]]=dict(group=p["group"],route=p["route"],indexed=bool(s.get("analysis")),start=time.time(),
        calls=0,failures=0,repeated=0,regressions=0,estimated_tool_tokens=0,seen=[],recent={})
    return p["route"]

def track(s,root,cmd,argv,mode):
    task=s.get("task") or {}
    if cmd=="task":
        goal=task["goal"]
        p=plan(s,root,mode(goal),True,len(task["criteria"]))
        return register(s,p)
    d=s.get("antpath",{}).get(task.get("id"))
    if d and cmd in ("attempt","check","checks","stage","flow","quality","archive"):
        if eligible(task) or cmd=="archive":
            d.setdefault("end",time.time())
        elif d.pop("end",None) is not None:
            d["regressions"]+=1
            if d.get("usage"):
                d["previous_usage"]=d.pop("usage")

def counts(x):
    return isinstance(x,dict) and set(x)==set(COUNTERS) and all(type(v)==int and 0<=v<=10**12 for v in x.values())

def meter(s,key,data):
    row=next(r for r in rows(s) if r["id"]==key) if key in s.get("antpath",{}) else None
    if not row or row.get("usage") or (not row["eligible"] and key==s.get("task",{}).get("id")):
        raise ValueError("Require one finished or archived assignment without a prior import")
    if (not isinstance(data,dict) or set(data)!={"source","route","phases","model","effort","accepted","complete"}
        or data["route"] not in routes(row["group"][0],row["indexed"])
        or data["source"]!="claude_code.token.usage" or data["complete"] is not True
        or type(data["accepted"])!=bool or data["accepted"] and not row["eligible"]
        or not all(isinstance(data[k],str) and re.fullmatch("[a-zA-Z0-9._-]{1,80}",data[k]) for k in ("model","effort"))
        or not isinstance(data["phases"],dict) or set(data["phases"])!=set(PHASES)
        or not all(counts(x) for x in data["phases"].values())
        or not sum(data["phases"]["initial"].values())
        or row["eligible"] and not all(sum(x.values()) for x in data["phases"].values())):
        raise ValueError("Expected complete owner-certified official phase counters and acceptance outcome")
    d=s["antpath"][key]
    old=d.get("previous_usage",{}).get("phases",{})
    if any(data["phases"][k][c]<v for k,x in old.items() for c,v in x.items()):
        raise ValueError("Cumulative usage cannot decrease")
    d.setdefault("suggested",d["route"])
    d.update(route=data["route"],usage=data)
    return aggregate(list(rows(s)))

def profile(items):
    measured=[r["usage"]["phases"] for r in items if r.get("usage")]
    counters={k:sum(phase[k] for row in measured for phase in row.values()) for k in COUNTERS}
    phases={k:sum(sum(row[k].values()) for row in measured) for k in PHASES}
    total=sum(counters.values())
    return dict(measured=len(measured),unknown=len(items)-len(measured),
                counters=counters if measured else None,phases=phases if measured else None,
                input_share_pct=round(100*(total-counters["output_tokens"])/total,2) if total else None,
                tool_calls_observed=sum(r.get("calls",0) for r in items),
                repeated_observed=sum(r.get("repeated",0) for r in items),
                note="Complete imports only. Input includes cache reads and creation. Observed tool counts may be partial.")

def command(args,s,root,mode):
    op,*rest=args or ["stats"]
    if op=="profile" and not rest:
        return profile(list(rows(s)))
    if op=="handoff" and not rest:
        import bundle
        return bundle.handoff(s.get("task"))
    if op in ("compare","meter"):
        raw=sys.stdin.buffer.read(1048577)
        if len(raw)>1048576:
            raise ValueError("Oversized input")
        data=json.loads(raw)
        if op=="compare":
            from ant_bench import compare
            return compare(data)
        return meter(s,rest[0],data)
    if op=="log" and len(rest)==1:
        return log_index(root,rest[0])
    if op=="plan":
        return plan(s,root,mode(rest[0]),True)
    if op=="stats":
        items=list(rows(s))
        if rest:
            items=[r for r in items if r["id"]==rest[0]]
        return dict(aggregate=aggregate(items),ledger=items[-10:],coverage="Tracked tasks. Owner-imported totals only. Estimates cover observed tool payloads only.")
    if op=="locate" and 1<=len(rest)<=8:
        data=project.inspect(root,cache=s.get("analysis"))
        hits=[]
        for path,info in data["files"].items():
            fields=[path,*info.get("interfaces",[]),*info.get("imports",[])]
            rank=sum(any(t.casefold() in f.casefold() for f in fields) for t in rest)
            if rank:
                hits.append((-rank,path))
        return dict(paths=[p for _,p in sorted(hits)[:15]],matches=len(hits),
                    **{k:data[k] for k in ("warning","skipped","scan_errors","unverified_count")})
    raise ValueError("Use antpath stats | plan QUERY | locate TERMS | meter ID")

def reduce_output(cmd,out):
    if cmd=="route":
        out["expertise"]=[item["id"] for item in out["expertise"]]
    if cmd=="map":
        out["sample"]={p:{k:v for k,v in x.items() if k not in ("hash","imports")} for p,x in out["sample"].items()}
    if cmd in ("task","check","checks","stage","attempt","checkpoint","flow") and out.get("task"):
        t=out["task"]
        out["task"]=dict(id=t["id"],attempts=len(t["attempts"]),checkpoints=len(t["checkpoints"]),
            criteria=[c["checks"][-1] if c["checks"] and c["checks"][-1]["status"]!="pass"
                      else "pass" if c["checks"] else "pending" for c in t["criteria"]])

def log_index(root,name):
    """Provide diagnostic line references without forwarding potentially sensitive text."""
    if not re.fullmatch(r"[a-zA-Z0-9_/-][a-zA-Z0-9_./-]*[.]log",name) or Path(name).anchor:
        raise ValueError("Use a project relative .log")
    path=root
    for part in Path(name).parts:
        if part.startswith(".") or part.casefold() in project.SKIP:
            raise ValueError("Unsupported log folder")
        path=path/part
        if project.linked(path):
            raise ValueError("Unsafe log")
    if not path.is_file() or path.stat().st_nlink!=1 or path.stat().st_size>16000000:
        raise ValueError("Unsupported log")
    hits={}
    lines=0
    with path.open("r",encoding="utf-8-sig",errors="strict") as file:
        for lines,line in enumerate(file,1):
            for token in set(re.findall(r"error|warn|fail|fatal|exception|skipp|traceback|regression|passed",line.lower())):
                hits.setdefault(token,[]).append(lines)
    return dict(log=name,lines=lines,diagnostics={k:dict(count=len(v),first=v[:20]) for k,v in hits.items()},
                warning="Keyword index only. Inspect full local diagnostics and exit status before accepting.")
