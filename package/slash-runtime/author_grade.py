"""Private examiner for original submissions. Never execute submitted code on the host."""
import hashlib,json,secrets,sys
from pathlib import Path
if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab,examiner,author_exam as exams

def fingerprint(src):
    return hashlib.sha256(src.encode("ascii")).hexdigest()

def assess(key,source,cases,public=False):
    reply=lab.exchange(dict(op="author",key=key,source=source,inputs=[x for x,_ in cases]))
    if "error" in reply:
        return [False]*len(cases),[reply] if public else []
    rows=reply["results"]
    if len(rows)!=len(cases):
        raise ValueError("Incomplete worker output")
    marks=examiner.score(cases,[row.get("value") for row in rows])
    failures=[]
    if public:
        for ok,(x,y),row in zip(marks,cases,rows):
            if not ok and len(failures)<2:
                failures.append(dict(input=x,expected=y,observed=str(row)[:400]))
    return marks,failures

def grade(key,source,baseline,seed,nonce,mode):
    if mode not in ("inspect","check","submit","evaluate"):
        raise ValueError("Invalid grade mode")
    receipt=dict(key=key,nonce=nonce,mode=mode,sha256=fingerprint(source),baseline=fingerprint(baseline))
    dev=exams.make(key,"development",seed)
    marks,failures=assess(key,source,dev,True)
    receipt.update(public=sum(marks),failures=failures)
    if mode in ("check","submit") and not failures:
        try:
            case=exams.regression(key,source)
            if any(case[0]==x for x,_ in dev):
                raise ValueError("Copied public test")
        except (ValueError,RecursionError):
            receipt["failures"]=[{"error":"Write a new valid # Repro: JSON input on the second line."}]
            return receipt
        old,_=assess(key,baseline,[case])
        new,evidence=assess(key,source,[case],True)
        receipt["regression_proved"]=not old[0] and new[0]
        if not receipt["regression_proved"]:
            receipt["failures"]=evidence or [{"error":"Starter also passes. Choose an input that exposes its defect."}]
            return receipt
    if mode in ("inspect","check") or (failures and mode!="evaluate"):
        return receipt
    # Draw once after freezing the exact submission. Isolate each implementation separately.
    cases=[pair for group in exams.SPLITS[1:] for pair in exams.make(key,group,secrets.randbits(128))]
    old,_=assess(key,baseline,cases)
    new,_=assess(key,source,cases)
    receipt["groups"]={}
    for i,group in enumerate(exams.SPLITS[1:]):
        a,b=old[i*8:i*8+8],new[i*8:i*8+8]
        receipt["groups"][group]=[sum(a),sum(b),sum(x and not y for x,y in zip(a,b))]
    return receipt

if __name__=="__main__":
    print(json.dumps(grade(**json.load(sys.stdin))))
