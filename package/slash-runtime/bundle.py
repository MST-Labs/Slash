"""Share context inside a single authorized assignment. Keep every acceptance criterion."""
import json

LIMIT=3
BYTES=12000

def batches(parts,limit=LIMIT):
    """Call only for work under one authorization, project and reviewer access boundary."""
    if type(limit)!=int or not 1<=limit<=LIMIT:
        raise ValueError("Invalid group size")
    result=[]
    group={}
    for key,value in parts.items():
        size=len(json.dumps({**group,key:value},ensure_ascii=False).encode())
        if group and (len(group)>=limit or size>BYTES):
            result.append(tuple(group))
            group={}
        group[key]=value
    if group:
        result.append(tuple(group))
    return result

def work(task):
    criteria=task["criteria"]
    groups=batches({i+1:c["requirement"] for i,c in enumerate(criteria)})
    return dict(criteria_groups=groups,review="one fresh review covering every group and artifact",
                checks="retain individual proofs; repeat after improvement and resolution")

def handoff(task):
    """Small handoff with the latest exact evidence for every criterion. Never a receipt."""
    if not task:
        raise ValueError("No current assignment")
    q=task.get("quality",{})
    if q.get("stage")!="improved" or any(q.get(k) for k in ("receipt","pending","returned","reviewer")):
        raise ValueError("Require improved work with no pending or existing review")
    from initial_work import fresh
    fresh(task,"checks_before_review")
    evidence=[]
    for i,c in enumerate(task["criteria"],1):
        if not c["checks"] or c["checks"][-1]["status"]!="pass":
            raise ValueError("Incomplete checks")
        latest=c["checks"][-1]
        evidence.append([i,c["requirement"],latest["command"],latest["outcome"]])
    return dict(assignment=task["id"],goal=task["goal"],evidence=evidence,
                improvements=[x["evidence"] for x in q["events"] if x["action"]=="improve"][-1],
                attach="Original requirements, actual authorized artifact paths, material failures and limitations")

def opening(args,mode):
    """Only for authorized engineering with a known focus and a rollback plan."""
    if args.count("--focus")!=1:
        raise ValueError("Use begin GOAL ROLLBACK CRITERION... --focus FILE...")
    i=args.index("--focus")
    if i<3 or len(args)-i not in range(2,14) or any(x.startswith("--") for x in args[i+1:]):
        raise ValueError("Supply goal, rollback, criteria and one to twelve focus files")
    goal,rollback,*criteria=args[:i]
    if mode(goal) not in ("develop","repair","optimize"):
        raise ValueError("Use route or resume first. begin is only for authorized changes.")
    return goal,rollback,criteria,list(dict.fromkeys(x.replace("\\","/") for x in args[i+1:]))

def receipt(task):
    """For final delivery or recovery. Never collapse away an unsuccessful check."""
    q=task.get("quality",{})
    failed=[]
    criteria=[]
    for n,c in enumerate(task["criteria"],1):
        history=c["checks"]
        for i,x in enumerate(history,1):
            if x["status"]!="pass":
                failed.append([n,i,x["status"],x["command"],x["outcome"]])
        last=history[-1] if history else {}
        criteria.append([n,c["requirement"],len(history),last.get("status","pending"),
                         last.get("command"),last.get("outcome")])
    detail=dict(id=task["id"],goal=task["goal"],focus=task.get("focus",[]),criteria=criteria,
                events=[[e["action"],*e["evidence"]] for e in q.get("events",[])],
                reviewer=q.get("invocation") or q.get("returned",{}).get("agentId"),
                checkpoints=[x["note"] for x in task["checkpoints"]])
    if failed:
        detail["unsuccessful"]=failed
    if task["attempts"]:
        detail["attempts"]=task["attempts"]
    return detail

def trim(out):
    """Omit only known empty optional collections. Keep counts, failures and warnings explicit."""
    for key in ("records","approved_memory"):
        if out.get(key)==[]:
            del out[key]
    mapping=out.get("map",{})
    for key in ("owners","duplicate_groups","decisions_and_issues","missing_from_scan"):
        if mapping.get(key)==[]:
            del mapping[key]
    if "evidence" in out:
        out["evidence"]="Caller checks. Receipt confirms review return only."
    if "bundle" in out:
        out["bundle"]={"criteria_groups":out["bundle"]["criteria_groups"],
                       "checks":"Individual proof at each stage. One fresh review."}
