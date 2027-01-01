"""Local read-only menu. No shell dispatch or provider calls."""
import collections, json, os, re, sys, unicodedata
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import antpath, initial_work, slash, author, engine3

NA="Not measured"
COLORS={"ok":"36;190;113","wait":"255;193;49","bad":"213;0;28"}
PAGES="overview capabilities router antpath tokens project tools lessons academy quality maintenance settings".split()
ALIASES=("improvements",)

def clean(value,width=70):
    return "".join(ch for ch in str(value) if unicodedata.category(ch)[0]!="C")[:width]

def show(value,fmt="{}"):
    return NA if value is None else fmt.format(value)

def snapshot(data):
    model=data.get("model")
    if isinstance(model,dict):
        model=model.get("display_name") or model.get("id")
    effort=data.get("effort") or data.get("effort_level")
    if isinstance(effort,dict):
        effort=effort.get("level")
    pct=(data.get("context_window") or {}).get("used_percentage")
    usd=(data.get("cost") or {}).get("total_cost_usd")
    return clean(model or NA),clean(effort or NA),show(pct,"{}%"),show(usd,"$"+"{:.4f}")

def dashboard(state,root,home,page="overview",data=None,color=False):
    if page not in PAGES and page not in ALIASES:
        return "Use /slash:menu "+ " | ".join(PAGES)
    t=state.get("task") or {}
    q=t.get("quality",{})
    stage=q.get("stage","initial") if t else "idle"
    checks=[c["checks"][-1]["status"] if c["checks"] else "pending" for c in t.get("criteria",[])]
    complete=initial_work.eligible(t)
    failed=any(x in ("fail","unsupported","skipped") for x in checks)
    blocked=stage=="blocked" or failed
    status="Idle" if not t else "Verified" if complete else "Blocked" if blocked else "In progress"
    reviewer="Recorded" if q.get("receipt") else "Returned" if q.get("returned") else "Pending" if q.get("pending") else "Not started"
    if stage=="blocked" and not q.get("receipt"):
        reviewer="Incomplete / blocked"
    row=next((r for r in antpath.rows(state) if r["id"]==t.get("id")),{})
    model,effort,context,cost=snapshot(data or {})
    text=["SLASH   /   "+page.upper()+"     "+clean(root.name,30)]
    def line(key,v,level=None):
        value=clean(v,108)
        if color and level:
            value=f"\033[38;2;{COLORS[level]}m{value}\033[0m"
        text.append(f"{key:<14} {value}")
    if page in ("overview","project"):
        line("Assignment",t.get("goal","No active assignment"))
        line("Execution",status+"  |  "+show(row.get("seconds"),"{:.0f} s"),"ok" if complete else "bad" if blocked else "wait")
        line("Model",model+"  |  Effort "+effort)
        line("Context",context+"  |  Task tokens "+show(row.get("tokens"),"{:,}"))
        line("API estimate",cost+"  |  Session estimate only, no invoice data")
        line("Verification",f"{checks.count('pass')}/{len(checks)} passed" if checks else NA,"bad" if failed else "ok" if checks and all(x=="pass" for x in checks) else "wait")
        line("Improvement",stage,"bad" if blocked else "ok" if complete else "wait")
        line("Fresh review",reviewer,"ok" if q.get("receipt") else "bad" if stage=="blocked" else "wait")
        line("AntPath",row.get("route","Idle")+"  |  Task savings "+NA)
        if page=="project":
            for i,(c,x) in enumerate(zip(t.get("criteria",[]),checks),1):
                line(f"Check {i}",x+"  "+c["requirement"],"ok" if x=="pass" else "wait" if x=="pending" else "bad")
            line("Next",initial_work.describe(t)["next"] if t else "Start a request in Slash")
            line("Details","/slash-report")
        else:
            text+=["","/slash:menu   overview   capabilities   router",
                   "              antpath    tokens         project",
                   "              tools      lessons        academy",
                   "              quality    maintenance    settings"]
    elif page=="router":
        line("Actual model",model)
        line("Actual effort",effort)
        line("Routing","Advisory: /slash:router <task>")
        line("Control","Use native /model and /effort to choose")
        line("Safety","No model or billing override")
    elif page=="tokens":
        evidence=engine3.meter(data or {})
        line("Host usage",evidence["status"])
        if evidence["status"]=="Measured":
            line("Visible messages",evidence["messages"])
            for key,amount in evidence["counters"].items():line(key.replace("_tokens","").replace("_"," "),f"{amount:,}")
            line("Total",f"{evidence['total']:,} tokens (includes cache traffic)")
            line("Scope",evidence["scope"])
            line("Host estimate",show(evidence.get("host_estimate"),"$"+"{:.4f}")+" (not invoice)")
        else:line("Reason",evidence.get("reason","Unknown"))
        cap=engine3.budget(home,data) if isinstance(data,dict) and isinstance(data.get("session_id"),str) else None
        line("Soft budget",show(cap,"{:,} tokens"))
        line("Set","/slash:budget 50000 or /slash:budget clear")
        line("Limit","Advisory between prompts; not a hard provider limit")
        line("Task savings","Not measured without equivalent validated baseline")
    elif page=="tools":
        counts=engine3.library_count(root)
        line("User skills",show(counts["user"]))
        line("Project skills",show(counts["project"]))
        line("ECC references",len(json.loads(Path(__file__).with_name("registry.json").read_text("utf8"))))
        line("MCP access","Not verified; use Claude /mcp")
        line("Free first","This page activates no paid API or connector")
    elif page=="quality":
        line("Assignment",t.get("goal","No active assignment"))
        line("Acceptance",f"{checks.count('pass')}/{len(checks)} passed" if checks else NA)
        line("Improve",stage)
        line("Fresh review",reviewer)
        for i,c in enumerate(t.get("criteria",[])[:12],1):line("Check "+str(i),checks[i-1]+" | "+c["requirement"])
        line("Finish gate","Eligible" if complete else "Not verified")
        line("Recovery","/slash:menu improvements")
    elif page=="maintenance":
        initial_work.verify_runtime(Path(__file__).resolve().parents[1])
        line("Integrity","Managed package verified")
        line("Writer policy","One active writer per top-level project")
        line("Recovery","Owner only: /slash:project recover after-stop")
        line("Old runtime","Retained with independent backup")
        line("Repair","No unattended security or billing changes")
    elif page=="capabilities":
        records=json.loads(Path(__file__).with_name("registry.json").read_text("utf8"))
        line("References",f"{len(records)} across {len(set(x['category'] for x in records))} categories")
        for kind,n in collections.Counter(x["kind"] for x in records).most_common():
            line(kind,n)
        line("Lookup","/slash-search <keywords>")
        line("Availability","References only. Verify tools before use.","wait")
    elif page=="academy":
        summary=author.run(["progress"],home)
        job=summary["job"]
        line("Training",job["status"],"bad" if job["status"]=="blocked" else "wait")
        for key in summary["topics"]:
            item=summary["scores"].get(key,{})
            line(key,show(item.get("passed"),"{}/40")+(" verified" if item.get("verified") else ""),"ok" if item.get("verified") else "wait")
        keys=author.store(home,lambda s:author.order(s,"weaknesses"))
        line("Focus next",", ".join(k for k in keys if not summary["scores"].get(k,{}).get("verified")) or "All verified")
        line("Start","/slash:academy train one | train weaknesses | improve")
        line("Requirement","Native included-only session authorization required","wait")
        line("Session","/slash:academy session pause | resume | stop")
        line("Inspect","/slash:menu lessons | improvements")
        line("Rollback",f"Owner only ({summary['rollback_depth']} available)")
    elif page=="antpath":
        items=list(antpath.rows(state))
        stats=antpath.aggregate(items)
        line("Assignments",f"{len(items)} tracked, {stats['unknown']} unmetered")
        line("Tokens/pass",show(stats["tokens_per_verified_success"],"{:,.1f}"))
        profile=antpath.profile(items)
        line("Input share",show(profile["input_share_pct"],"{}%")+"  |  includes cache")
        if profile["tool_calls_observed"]:
            line("Tool calls",f"{profile['tool_calls_observed']} observed | {profile['repeated_observed']} repeated")
        for key in sorted({r["route"] for r in items}):
            group=antpath.aggregate([r for r in items if r["route"]==key])
            line(key,f"{group['assignments']} runs | tokens "+show(group["total_tokens"],"{:,}"))
        line("Task savings",NA+"  |  no matched task baseline")
        line("Offline test","/slash:academy antpath")
        sample=Path(__file__).with_name("trial.json")
        if sample.is_file():
            trial=json.loads(sample.read_text("utf8"))
            if "delta" in trial:
                line("Measured run",f"{trial['totals'][0]:,} full  |  {trial['totals'][1]:,} AntPath")
                line("Lab sample",f"{trial['delta']:,} fewer tokens | one synthetic audit","ok" if trial["delta"]>0 else "wait")
            if trial.get("coding"):
                coding=trial["coding"]
                line("Coding trial",f"{coding['separate']:,} separate | {coding['combined']:,} grouped")
                line("Three files",f"{coding['percent']}% fewer tokens | 120/120 in both runs","ok")
    elif page=="lessons":
        lessons=[v for v in state.get("memory",{}).values() if v["layer"]=="lesson" and v["status"]=="verified"]
        line("Verified",len(lessons))
        for lesson in lessons[-6:]:
            line("Lesson",lesson["text"])
        line("All records","/slash-memory list")
    elif page=="improvements":
        candidate=state.get("candidate")
        line("Proposal","Pending" if candidate else "None","wait")
        if candidate:
            line("Target",candidate["rule"].get("target","Unknown"))
            line("Change",candidate["rule"].get("phrase","Unknown"))
        line("Approved rules",len(state.get("rules",[])))
        line("Academy","/slash:menu academy  |  owner-only CLI rollback")
        line("Local rule","Owner CLI only: slash.py learn rollback approved")
    else:
        line("Host","Claude Code  |  /model  /context  /usage")
        line("Router","/slash:router | native advisory; no AMR dependency","wait")
        line("Status strip","Optional, no global settings changed")
        line("Version",slash.VERSION)
        line("Recovery","/slash:menu improvements")
    return "\n".join(text)

def render(root,home,page="overview",data=None,color=False):
    return dashboard(slash.execute(["state","export"],root,home),root,home,page,data,color)

def session_info(data,folder):
    """Launcher-only transient metadata. No source, requests or credential values."""
    marker=folder/("display-"+initial_work.digest(data["session_id"]))
    if marker.is_symlink() or marker.resolve()!=marker:
        return data
    values=json.loads(marker.read_text("utf8")) if marker.is_file() else {}
    if data["hook_event_name"]=="UserPromptSubmit":
        return {**values,**data}
    model=data.get("to_model") or data.get("model")
    effort=(data.get("effort") or {}).get("level") if isinstance(data.get("effort"),dict) else None
    if isinstance(model,str) and re.fullmatch(r"[a-zA-Z0-9._\[\]-]{1,70}",model):
        if values.get("model")!=model:
            values={"model":model}
    if effort in ("low","medium","high","xhigh","max"):
        values["effort_level"]=effort
    if values:
        marker.write_text(json.dumps(values),"utf8")
    return data

def intercept(data,home=None):
    if data.get("hook_event_name")!="UserPromptSubmit" or data.get("agent_id"):
        return None
    prompt=data.get("prompt","")
    if not isinstance(prompt,str) or not re.match(r"^/slash:menu(?:\s|$)",prompt.strip()):
        return None
    try:
        page=prompt.strip()[11:].strip().lower() or "overview"
        result=render(Path(data["cwd"]).resolve(strict=True),home or storage(),page,{**data,"effort_level":os.getenv("CLAUDE_EFFORT") or data.get("effort_level")},color="NO_COLOR" not in os.environ)
    except Exception:
        result="Slash menu unavailable. Check local project state."
    return {"decision":"block","reason":result,"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","suppressOriginalPrompt":True}}

def storage():
    return Path(__file__).resolve().parents[1]/"native-data"

def strip(data):
    model,effort,ctx,cost=snapshot(data)
    return f"Slash | {model} | {effort} | ctx {ctx} | API est. {cost}"

if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf8")
    page=sys.argv[1] if len(sys.argv)>1 else "overview"
    if page=="strip":
        print(strip(json.load(sys.stdin.buffer)))
    else:
        print(render(Path.cwd(),storage(),page,color=sys.stdout.isatty() and "NO_COLOR" not in os.environ))
