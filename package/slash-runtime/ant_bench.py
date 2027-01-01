"""Offline Academy. Measure retrieval bytes, never convert them to Claude usage."""
import itertools, json, random, secrets, statistics, tempfile, time
from pathlib import Path
import project, antpath

def fixture(root,rng,n):
    name="module_"+format(rng.getrandbits(48),"x")
    (root/(name+".py")).write_text("def calculate(value): return value+1\n")
    wanted=[]
    for i in range(n):
        file=f"test_{i}.py"
        target=name if i%4==0 else "unrelated"
        if target==name:
            wanted.append(file)
        (root/file).write_text(f"from {target} import calculate\n")
    return name+".py",sorted(wanted)

def trial(root,key,wanted,route):
    start=time.perf_counter()
    files=project.inspect(root,focus=key)
    if route=="full":
        out=files
    elif route=="symbols":
        out={p:x["imports"] for p,x in files["files"].items() if key[:-3] in x.get("imports",[])}
    else:
        out={"affected_tests":files["affected_tests"]}
    size=len(json.dumps(out).encode())
    hits=sorted(out) if route=="symbols" else out["affected_tests"]
    return dict(bytes=size,passed=hits==wanted,ms=(time.perf_counter()-start)*1000)

def run(seed=None):
    seed=secrets.randbits(48) if seed is None else seed
    rng=random.Random(seed)
    paths=antpath.routes("repair",True)
    train=[]
    tests=[]
    for i,n in enumerate([4,8,12,16]*3+[20,24,28,32,36,40]*2):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            key,wanted=fixture(root,rng,n)
            names=["full",*paths]
            rng.shuffle(names)
            results={k:trial(root,key,wanted,k) for k in names}
        if i<12:
            for k in paths:
                r=results[k]
                train.append(dict(start=i,route=k,tokens=r["bytes"],verified=r["passed"],seconds=r["ms"]/1000,retries=0,regressions=0))
        else:
            tests.append(results)
    costs=antpath.estimates(paths,train,12)
    baseline=min(paths,key=lambda k:costs[k]["score"])
    def objective(params):
        p=antpath.probabilities(paths,costs,train,params)
        return sum(p[r["route"]]*(r["tokens"] if r["verified"] else 1e6) for r in train)
    params=min(itertools.product((.5,1.5),(1,2),(.1,.4),(.02,.1)),key=objective)
    weights=antpath.probabilities(paths,costs,train,params)
    choices=rng.choices(list(paths),weights=list(weights.values()),k=len(tests))
    metrics={}
    for arm,keys in (("full_local_output",["full"]*len(tests)),("local_first",["symbols"]*len(tests)),
                     ("cost_aware",[baseline]*len(tests)),("academy_aco",choices)):
        runs=[r[k] for r,k in zip(tests,keys)]
        sizes=[r["bytes"] for r in runs]
        metrics[arm]=dict(n=len(runs),passed=sum(r["passed"] for r in runs),bytes=sum(sizes),
                          sd_bytes=round(statistics.stdev(sizes),2),mean_ms=round(statistics.mean(r["ms"] for r in runs),3))
    return dict(seed=seed,training=12,held_out=len(tests),params=params,probabilities=weights,results=metrics,
                scope="Synthetic Python dependency retrieval only. Bytes and retrieval time exclude model and review.",
                claude_ecc=None,actual_tokens=None,production_aco=False)

def compare(data):
    """Owner supplied held-out results. No promotion or arbitrary metadata persistence."""
    arms=("claude_ecc","local_first","antpath")
    if not isinstance(data,list) or not data:
        raise ValueError("Missing observations")
    seen=set()
    conditions=set()
    groups={k:[] for k in arms}
    measures=("tokens","review_tokens","ms","retries","regressions","correct","completed")
    for r in data:
        if (set(r)!={"arm","case","conditions","held_out",*measures} or r["held_out"] is not True
                or r["arm"] not in groups or any(type(r[k])!=int or r[k]<0 for k in measures)
                or not r["tokens"] or not r["ms"] or r["review_tokens"]>r["tokens"]
                or not 0<=r["correct"]<=r["completed"]<=1 or r["completed"] and not r["review_tokens"]
                or not all(isinstance(r[k],str) and len(r[k])==64 and all(c in "0123456789abcdef" for c in r[k]) for k in ("case","conditions"))
                or (r["case"],r["arm"]) in seen):
            raise ValueError("Invalid or duplicate observation")
        seen.add((r["case"],r["arm"]))
        conditions.add(r["conditions"])
        groups[r["arm"]].append(r)
    if len(conditions)!=1 or len(seen)!=3*len({x for x,_ in seen}):
        raise ValueError("Require complete matched arms with identical conditions")
    result={}
    for k,items in groups.items():
        total={field:sum(x[field] for x in items) for field in measures}
        result[k]=dict(total,n=len(items),sd_tokens=statistics.pstdev(x["tokens"] for x in items),
                       tokens_per_verified_success=total["tokens"]/total["correct"] if total["correct"] else None)
    a=result["antpath"]
    return dict(results=result,token_difference={k:result[k]["tokens"]-a["tokens"] for k in arms[:-1]},
                evidence="Owner supplied, not independently authenticated. Production ACO remains disabled.")
