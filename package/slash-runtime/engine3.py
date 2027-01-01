"""Slash 3 local token and tool observations. No provider calls, raw prompt storage or model selection."""
import json,re,os,stat,uuid
from pathlib import Path
import scope3
COUNTERS=("input_tokens","output_tokens","cache_read_input_tokens","cache_creation_input_tokens")
MAX_TRANSCRIPT_BYTES=64*1024*1024
def meter(data,transcript_root=None):
    if not isinstance(data,dict):return {"status":"Not measured","reason":"No host session metadata"}
    sid=data.get("session_id");raw=data.get("transcript_path")
    if not isinstance(sid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{4,128}",sid) or not isinstance(raw,str):return {"status":"Not measured","reason":"No host transcript reference"}
    try:
        p=Path(raw).absolute();root=Path(transcript_root or scope3.GLOBAL/"projects").resolve(strict=True)
        if p.name!=sid+".jsonl" or not p.is_relative_to(root) or p.resolve()!=p or p.is_symlink() or p.is_junction() or not p.is_file():raise ValueError("Transcript binding not verified")
        usage={};synthetic=0;bad=0;observed=False;incomplete=0;cost=None;host_models=False;consumed=0
        with p.open("rb") as f:
            before=os.fstat(f.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:raise ValueError("Unsafe transcript file")
            if before.st_size>MAX_TRANSCRIPT_BYTES:return {"status":"Not measured","reason":"Transcript exceeds safe inspection bound"}
            while consumed<MAX_TRANSCRIPT_BYTES:
                line=f.readline(MAX_TRANSCRIPT_BYTES-consumed+1)
                if not line:break
                consumed+=len(line)
                if consumed>MAX_TRANSCRIPT_BYTES:return {"status":"Partial","reason":"Transcript grew beyond the inspection bound"}
                try:d=json.loads(line.decode("utf-8-sig"))
                except (ValueError,TypeError,UnicodeError):bad+=1;continue
                if not isinstance(d,dict):bad+=1;continue
                if d.get("type")=="cost-state":
                    observed=True;c=d.get("totalCostUSD")
                    if isinstance(c,(int,float)) and c>=0:cost=c
                    host_models=host_models or bool(d.get("modelUsage"))
                if d.get("type")!="assistant":continue
                m=d.get("message") or {}
                if not isinstance(m,dict):incomplete+=1;continue
                if m.get("model")=="<synthetic>":synthetic+=1;continue
                u=m.get("usage");k=m.get("id")
                if not isinstance(u,dict) or not isinstance(k,str) or not k or any(type(u.get(x))!=int or u[x]<0 for x in COUNTERS):incomplete+=1;continue
                usage[k]={x:u[x] for x in COUNTERS};observed=True
            after=os.fstat(f.fileno());current=p.stat()
            stamp=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns)
            if stamp(before)!=stamp(after) or stamp(after)!=stamp(current):return {"status":"Partial","reason":"Host transcript changed while being inspected"}
        if not usage and (host_models or (cost is not None and cost>0)):return {"status":"Partial","reason":"Host reports usage or cost but visible assistant counters are absent"}
        if bad or incomplete:return {"status":"Partial","reason":"Some host records are incomplete; no total asserted","messages":len(usage)}
        if not observed:return {"status":"Not measured","reason":"No host usage record"}
        totals={k:sum(r[k] for r in usage.values()) for k in COUNTERS}
        return {"status":"Measured","messages":len(usage),"synthetic":synthetic,"counters":totals,"total":sum(totals.values()),"host_estimate":cost,"scope":"visible current transcript only; critic/resumed usage may be absent"}
    except (OSError,ValueError,TypeError,UnicodeError):return {"status":"Not measured","reason":"Host transcript unavailable or unverified"}
def budget(home,d):
    f=home/"budgets"/(scope3.sid(d)+".json")
    if not f.exists():return None
    if f.resolve()!=f or f.is_symlink() or f.stat().st_nlink!=1:raise ValueError("Unsafe budget file")
    j=json.loads(f.read_text("utf8"))
    cap=j.get("soft_tokens")
    return cap if type(cap)==int and 1000<=cap<=10000000 else None
def set_budget(home,d,cap):
    if d.get("agent_type")!="slash" or d.get("agent_id") or d.get("hook_event_name")!="UserPromptSubmit":raise ValueError("User prompt required")
    expected="/slash:budget "+("clear" if cap is None else str(cap))
    if d.get("prompt","").strip()!=expected:raise ValueError("Exact owner command required")
    if cap is not None and (type(cap)!=int or not 1000<=cap<=10000000):raise ValueError("Budget must be between 1000 and 10000000 tokens")
    f=scope3.safe_dir(home/"budgets")/(scope3.sid(d)+".json");tmp=f.with_name(f.name+"."+uuid.uuid4().hex+".pending")
    if f.is_symlink() or (f.exists() and f.stat().st_nlink!=1):raise ValueError("Unsafe budget record")
    try:
        with tmp.open("x",encoding="utf8") as h:json.dump({"soft_tokens":cap},h)
        tmp.replace(f)
    finally:
        if tmp.is_file() and not tmp.is_symlink():tmp.unlink()
    return cap
def budget_notice(home,data):
    if not isinstance(data,dict) or not isinstance(data.get("session_id"),str):return ""
    cap=budget(home,data)
    if cap is None:return ""
    m=meter(data)
    if m.get("status")!="Measured":return ""
    n=m["total"]
    if n>=cap:return " Slash soft token budget reached; report consumed usage, plan the shortest verified remaining steps, do not claim a hard provider limit."
    if n>=cap*.8:return " Slash soft token budget above 80%; reuse valid evidence and keep work focused."
    return ""
def library_count(root):
    result={}
    for name,p in (("user",scope3.GLOBAL/"skills"),("project",root/".claude/skills")):
        try:
            if p.resolve()!=p or p.is_symlink() or p.is_junction():result[name]=None
            elif not p.is_dir():result[name]=0
            else:result[name]=sum(1 for c in p.iterdir() if c.is_dir() and not c.is_symlink() and not c.is_junction() and (c/"SKILL.md").is_file())
        except OSError:result[name]=None
    return result
