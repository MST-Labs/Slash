"""Independent offline grader. Only a fixed program ID and aggregate marks leave this process."""
import json, secrets, sys
from pathlib import Path
if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import examiner, lab, learner, workshop, project_exam

def evaluate(key,base,train,nonce,hint=None):
    sources=learner.programs(key)
    project=key in workshop.LEVEL
    selected=base
    tried=0
    trace=[]
    variant=secrets.token_hex(4)
    def cases(split):
        if project:
            return project_exam.assess_cases(key,split,secrets.randbits(128))
        return examiner.make(key,split,secrets.randbits(128))
    def run(op,programs,pairs):
        job=dict(op=op,programs=programs,inputs=[x for x,_ in pairs])
        if project:
            job.update(project=key,variant=variant)
        rows=lab.exchange(job)["results"]
        if len(rows)!=len(programs) or any(len(r["values"])!=len(pairs) for r in rows):
            raise ValueError("Incomplete lab response")
        return [examiner.score(pairs,r["values"]) for r in rows]
    if train and project:
        selected,tried,trace=workshop.repair(key,base,cases("development"),run,hint)
    elif train:
        tried=len(sources)
        results=run("develop",sources,cases("development"))
        selected=learner.select([sum(r) for r in results],base)
    # Freeze both submissions before drawing any exam cases.
    pair=[sources[base],sources[selected]]
    batches={s:cases(s) for s in examiner.SPLITS}
    old,new=run("grade",[base,selected] if project else pair,[p for batch in batches.values() for p in batch])
    groups={}
    start=0
    for name,batch in batches.items():
        end=start+len(batch)
        a,b=old[start:end],new[start:end]
        groups[name]=[len(a),sum(a),sum(b),sum(x and not y for x,y in zip(a,b))]
        start=end
    extra=dict(level=workshop.LEVEL[key],trace=trace,variant=variant,hint=hint,
               modules=list(workshop.FILES),executed_hashes=[
                   learner.identity(json.dumps(workshop.generate(key,i,variant),sort_keys=True))
                   for i in (base,selected)]) if project else {}
    return dict(key=key,nonce=nonce,base=base,selected=selected,train=train,
                hashes=list(map(learner.identity,pair)),groups=groups,
                tried=tried,**extra)

if __name__=="__main__":
    try:
        print(json.dumps(evaluate(**json.load(sys.stdin))))
    except lab.Blocked as exc:
        sys.exit(str(exc))
