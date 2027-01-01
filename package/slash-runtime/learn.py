"""Constrained learning. Only changes the rank of one local reference for matching queries."""
import hashlib, json, re
import retrieve
from functools import lru_cache
from pathlib import Path

# Configure only in an owner-reviewed release. The grading key never lives here.
EVALUATOR_PUBLIC_KEY = None

def verify(report):
    if not EVALUATOR_PUBLIC_KEY:
        raise ValueError("No trusted evaluator configured. Promotion disabled.")
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        raise ValueError("Optional signature verifier unavailable") from None
    signature=bytes.fromhex(report.pop("signature"))
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(EVALUATOR_PUBLIC_KEY)).verify(
            signature,json.dumps(report,sort_keys=True).encode())
    except InvalidSignature:
        raise ValueError("Invalid evaluator signature") from None
    report["signature"]=signature.hex()

def words(s):
    return re.findall(r"[\w+#-]+",s.lower())

def rank(query,rules,limit=5):
    rows=retrieve.search(query,limit)
    for rule in rules:
        if rule.get("library")!=library():
            continue
        phrase=words(rule["phrase"])
        tokens=words(query)
        if any(tokens[i:i+len(phrase)]==phrase for i in range(len(tokens))):
            item=retrieve.get(rule["target"])
            if item["availability"].startswith("Restricted"):
                continue
            first={k:item[k] for k in ("id","description","category","availability")}
            rows=[first]+[r for r in rows if r["id"]!=first["id"]]
    return rows[:limit]

def evaluate(cases,rules):
    rows=[]
    for query,target in cases:
        retrieve.get(target)
        choices=rank(query,rules)
        rows.append(bool(choices and choices[0]["id"]==target))
    return rows

@lru_cache(maxsize=1)
def library():
    h=hashlib.sha256()
    for file in ("registry.json","lookup.json","retrieve.py","learn.py"):
        h.update(Path(__file__).with_name(file).read_bytes())
    return h.hexdigest()

def fingerprint(data):
    return hashlib.sha256(json.dumps([data,library()],sort_keys=True).encode()).hexdigest()

def run(args,state,now):
    action,*a=args
    rules=state.get("rules",[])
    if action=="history":
        return {k:state.get(k) for k in ("rules","candidate","history")}
    if action=="propose":
        uid,phrase,target,diagnosis=a
        lesson=state.get("memory",{}).get(uid,{})
        if lesson.get("layer")!="lesson" or lesson.get("status")!="verified":
            raise ValueError("Verified lesson required")
        if retrieve.get(target)["availability"].startswith("Restricted"):
            raise ValueError("Restricted target")
        if not 2<=len(words(phrase))<=10 or len(rules)>=24:
            raise ValueError("Use 2–10 distinctive words. Limit 24 active revisions")
        if state.get("candidate"):
            raise ValueError("Reject or promote pending proposal first")
        rule=dict(phrase=phrase,target=target,lesson=uid,diagnosis=diagnosis,at=now,library=library())
        baseline=evaluate([(phrase,target)],rules)
        candidate=evaluate([(phrase,target)],rules+[rule])
        state["candidate"]=dict(rule=rule,baseline=baseline,development=candidate,
                                revision=fingerprint([rules,rule]))
        return state["candidate"]
    if action=="rollback" and a==["approved"] and rules:
        event={"reverted":rules.pop()}
        state.pop("candidate",None)
    elif action=="reject" and not a and state.get("candidate"):
        event={"rejected":state.pop("candidate")}
    elif action=="promote" and len(a)==2 and a[1]=="approved":
        c=state["candidate"]
        report=json.loads(a[0])
        verify(report)
        if c["baseline"]!=[False] or c["development"]!=[True] or report["revision"]!=fingerprint([rules,c["rule"]]):
            raise ValueError("Stale revision or no development gain")
        for group in ("heldout","regression","security","recovery"):
            n,old,new,lost=report[group]
            if any(type(x)!=int for x in (n,old,new,lost)) or not (0<=old<=new<=n and n>=2 and lost==0):
                raise ValueError("Invalid paired outcomes or regression")
            if (group=="heldout" and new<=old) or (group!="heldout" and new!=n):
                raise ValueError("Insufficient independent improvement")
        rules=state.setdefault("rules",[])
        rules.append(c["rule"])
        event={"promoted":state.pop("candidate"),"owner_attested":report}
    else:
        raise ValueError("Invalid transition or missing owner approval")
    state.setdefault("history",[]).append(dict(at=now,**event))
    return event
