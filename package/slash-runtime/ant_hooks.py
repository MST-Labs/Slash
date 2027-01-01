"""Agent-scoped observations. Never save raw tool arguments or output."""
import json, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import antpath, initial_work, slash
from initial_work import digest

def observe(data,state):
    t=state.get("task") or {}
    d=state.get("antpath",{}).get(t.get("id"))
    if not d or d.get("end"):
        return {}
    event=data["hook_event_name"]
    session=digest(data["session_id"])
    if d.get("session")!=session:
        response=data.get("tool_response")
        if (event!="PostToolUse" or data.get("tool_name")!="Bash" or not isinstance(response,dict)
                or response.get("is_error") or t["id"] not in str(response.get("stdout",""))):
            return {}
        command=data.get("tool_input",{}).get("command","")
        if "slash.py" not in command or not any(" "+k in command for k in ("task ","resume ","begin ")):
            return {}
        d["session"]=session
        d["recent"]={}
    if event=="PreCompact":
        d["checkpoint"]=dict(stage=initial_work.describe(t),criteria=[len(c["checks"]) for c in t["criteria"]],
                             decisions=len(t["checkpoints"]),attempts=len(t["attempts"]))
        return {}
    if not data.get("tool_use_id"):
        return {}
    uid=digest(session+data["tool_use_id"])
    if uid in d["seen"]:
        return {}
    d["seen"].append(uid)
    tool=data["tool_name"]
    args=json.dumps(data.get("tool_input"),sort_keys=True,ensure_ascii=False)
    response=data.get("tool_response")
    payload=json.dumps(response if response is not None else data.get("error"),ensure_ascii=False)
    d["estimated_tool_tokens"]+=(len((args+payload).encode())+3)//4
    failed=event=="PostToolUseFailure" or bool(isinstance(response,dict) and response.get("is_error"))
    d["calls"]+=1
    d["failures"]+=int(failed)
    if tool=="Agent" and isinstance(response,dict) and response.get("status")=="completed":
        usage=response.get("usage")
        if isinstance(usage,dict):
            partial={k:usage.get(k) for k in antpath.COUNTERS}
            if antpath.counts(partial):
                d["agent_last_request_only"]=partial
    fingerprint=digest(tool+args+initial_work.describe(t)["stage"])
    prior=d["recent"].get(fingerprint)
    d["recent"][fingerprint]=failed
    if tool in ("Edit","Write","Bash") and not failed:
        d["recent"]={}
    if prior is not None:
        d["repeated"]+=1
        if prior and failed or tool in ("Read","Glob","Grep","WebFetch","WebSearch"):
            msg="Repeated failure. Change method or record blocker." if failed else "Repeated lookup. Reuse valid evidence unless freshness or verification requires another check."
            return {"hookSpecificOutput":{"hookEventName":event,"additionalContext":msg}}
    return {}

def handle(data,home):
    if data.get("hook_event_name")=="UserPromptSubmit":
        if os.environ.get("MST_SLASH_SESSION"):
            return {}
        import control
        return control.intercept(data,home) or {}
    if (data.get("agent_type")=="slash-critic" and data.get("tool_name")=="SubagentHandback"
            and not os.environ.get("MST_SLASH_SESSION")):
        folder=home/"ant-reviews"
        if folder.is_dir() and folder.resolve()==folder:
            return initial_work.event(data,folder,home)
        return {}
    if data.get("agent_type")!="slash" or data.get("agent_id"):
        return {}
    kind=data["hook_event_name"]
    root=Path(data["cwd"]).resolve(strict=True)
    if not os.environ.get("MST_SLASH_SESSION") and data.get("tool_name")=="Agent":
        folder=home/"ant-reviews"
        if folder.resolve()!=folder:
            raise ValueError("Unsafe metadata path")
        folder.mkdir(parents=True,exist_ok=True)
        marker=folder/digest(data["session_id"])
        if kind=="PreToolUse" and marker.is_file() and marker.read_text() in ("returned","incomplete"):
            marker.unlink()
        if kind=="PostToolUseFailure":
            gate=initial_work.event(dict(data,hook_event_name="PostToolUse",tool_response={"status":"failed"}),folder,home)
            gate={}
        else:
            gate=initial_work.event(data,folder,home)
        if kind=="PreToolUse":
            return gate
    else:
        gate={}
    if kind in ("PostToolUse","PostToolUseFailure","PreCompact") and (home/(initial_work.project_id(root)+".sqlite")).is_file():
        tip=slash.execute(["report"],root,home,_hook=lambda state:observe(data,state))
        return gate or tip
    return gate
