"""Initial work. Native session event adapter and tracked assignment transitions."""

import json, os, re, subprocess

from pathlib import Path

from datetime import datetime, timezone



NAME="Initial work"

STEPS={

    "initial":"Perform the request yourself and verify a provisional draft.",

    "drafted":"Improve the draft in scope. Recheck affected requirements before review.",

    "improved":"Request one new slash-critic with Requirements, Deliverable and Evidence sections.",

    "blocked":"No completion. Use flow resolve with actual resolution evidence, then repeat every check.",

    "reviewed":"Evaluate findings, fix confirmed issues and rerun affected checks.",

    "recheck":"Resolve the blocker and collect new verification evidence. Do not start another review.",

    "finished":"Report verified outcomes, improvements, reviewer, findings, fixes and limitations."

}

def describe(task=None):

    stage=(task or {}).get("quality",{}).get("stage","initial")

    log=(task or {}).get("quality",{})

    next_step=STEPS[stage]

    if stage=="improved" and log.get("returned"):

        next_step="Evaluate the completed critique and use flow review with its agentId. Do not start a second review."

    elif stage=="improved" and log.get("pending"):

        next_step="Review pending. If interrupted without a result, record the blocker before recovery."

    return dict(flow=NAME,stage=stage,next=next_step)



def complete(task):

    return bool(task) and all(c["checks"] and c["checks"][-1]["status"]=="pass" for c in task["criteria"])



def eligible(task):

    log=(task or {}).get("quality",{})

    return complete(task) and log.get("stage")=="finished" and bool(log.get("receipt"))



from scope3 import digest, identity as project_id

def hook_context(text,kind):
    return {"hookSpecificOutput":{"hookEventName":kind,"additionalContext":text}}


def review_receipt(root,task,agent_id):

    log=task["quality"]

    result=log.get("returned",{})

    if (result.get("agent")!=digest(agent_id) or result.get("status")!="completed"

            or result.get("assignment")!=digest(project_id(root)+task["id"])

            or not result.get("critique") or result.get("started","")<next(e["at"] for e in log["events"] if e["action"]=="improve")):

        raise ValueError("Wrong reviewer or stale result")

    return result



def reset_checks(task):

    log=task.get("quality",{})

    counts=[len(c["checks"]) for c in task["criteria"]]

    stage=log.get("stage")

    if stage=="drafted":

        log["checks_at_draft"]=counts

    elif stage in ("reviewed","finished","recheck"):

        log.update(stage="recheck",checks_at_review=counts)

    elif stage=="improved":

        log["checks_before_review"]=counts



def fresh(task,field):

    previous=task["quality"].get(field)

    if previous is None:

        return

    counts=[len(c["checks"]) for c in task["criteria"]]

    if not isinstance(previous,list):

        previous=[previous]*len(counts)

    stale=[i for i,(before,after) in enumerate(zip(previous,counts,strict=True),1) if after<=before]

    if stale:

        raise ValueError(f"Fresh checks required for criteria {stale}")



def quality(args,task,state,t,root):

    op,*a=args

    log=task.setdefault("quality",{"stage":"initial","events":[]})

    stage=log["stage"]

    allowed={"draft":(("initial",),1,"drafted"),

             "improve":(("drafted",),2,"improved"),

             "blocked":(("improved","reviewed","blocked","recheck"),1,"blocked"),

             "resolve":(("blocked",),1,"improved"),

             "review":(("improved",),2,"reviewed"),

             "finish":(("reviewed","recheck"),2,"finished")}

    stages,n,new=allowed[op]

    if stage not in stages or len(a)!=n or (op not in ("blocked","resolve") and not complete(task)):

        raise ValueError("Check stage order, required evidence and acceptance outcomes")

    counts=[len(c["checks"]) for c in task["criteria"]]

    if op=="draft":

        log["checks_at_draft"]=counts

    if op in ("improve","finish"):

        fresh(task,"checks_at_draft" if op=="improve" else "checks_at_review")

    if op=="resolve":

        if "reviewer" in log:

            new="recheck"

            log["checks_at_review"]=counts

        else:

            log["checks_before_review"]=counts

            log.pop("pending",None)

    if op=="review":

        fresh(task,"checks_before_review")

        if "reviewer" in log or any(x.get("quality",{}).get("invocation")==a[0] for x in state.get("archive",[])):

            raise ValueError("Reused review")

        receipt=review_receipt(root,task,a[0])

        log.update(reviewer="slash-critic",invocation=a[0],checks_at_review=counts,receipt=receipt)

        log.pop("returned",None)

    if op=="finish" and not log.get("receipt"):

        raise ValueError("Unverified legacy review. Checkpoint and archive before a new assignment.")

    if op=="finish" or (op=="blocked" and "reviewer" in log):

        log["checks_at_review"]=counts

    log["events"].append(dict(action=op,evidence=a,at=t))

    log["stage"]=new



def suggestions(prompt):

    """Only public capability IDs leave this lookup. Never echo user input."""

    if not isinstance(prompt,str) or not prompt.strip():

        return ""

    if __package__:

        from . import retrieve

    else:

        import retrieve

    hits=[r["id"] for r in retrieve.search(prompt[:4096],8)

          if r["id"].startswith(("skill:","agent:")) and not r["availability"].startswith("Restricted")]

    return " Local reference IDs for show (never delegate): "+", ".join(hits[:3]) if hits else ""



def tracked_event(root,home,key,binding,started,record=None):

    """Reserve and complete a single review in the same project transaction as the ledger."""

    if __package__:

        from . import slash

    else:

        import slash

    def update(state):

        task=state.get("task") or {}

        log=task.get("quality",{})

        if task.get("id")!=key or log.get("stage")!="improved" or log.get("returned") or not complete(task):

            raise ValueError("Review requires the matching improved task with passing checks and no prior result.")

        fresh(task,"checks_before_review")

        if record is None:

            if log.get("pending"):

                raise ValueError("Review already pending. Record an interruption before recovery.")

            log["pending"]=dict(binding=binding,started=started)

        else:

            if log.get("pending")!={"binding":binding,"started":started}:

                raise ValueError("Unmatched review response")

            del log["pending"]

            log["returned"]=record

    slash.execute(["report"],root,home,_hook=update)



def critique_digest(blocks,key):

    if not isinstance(blocks,list):

        return None

    text="\n".join(b["text"] for b in blocks if isinstance(b,dict) and b.get("type")=="text"

                   and isinstance(b.get("text"),str)).strip()

    if (re.findall(r"(?im)^Reviewed:[ \t]*(\S+)[ \t]*\r?$",text)!=[key]

            or re.search(r"(?im)^[ \t]*Blocked:",text)

            or any(not re.search(r"(?im)^"+heading+r":[ \t]*\S",text) for heading in ("Evidence","Findings"))):

        return None

    return digest(text)



def event(data,scratch,home=None):

    """One foreground reviewer per user request. No transcript, prompt or answer stored."""

    if (data.get("agent_type")=="slash-critic" and data.get("agent_id")

            and data.get("hook_event_name")=="PostToolUse" and data.get("tool_name")=="SubagentHandback"):

        # Some Claude modes return only a delivery notice in the parent Agent result.

        text=data.get("tool_input",{}).get("message","")

        if not isinstance(text,str):

            return {}

        key=re.search(r"(?im)^Reviewed:[ \t]*([a-z0-9_-]{4,80})[ \t]*\r?$",text)

        if key:

            fingerprint=critique_digest([{"type":"text","text":text}],key[1].lower())

            session=digest(data["session_id"])

            marker=scratch/session

            if fingerprint and marker.is_file() and not marker.is_symlink():

                raw=marker.read_text()

                if raw.startswith("{"):

                    pending=json.loads(raw)

                    if pending.get("assignment")==key[1].lower():

                        token=digest(session+data["agent_id"]+pending["binding"])

                        with (scratch/("handback-"+token)).open("x") as f:

                            f.write(fingerprint)

        return {}

    if not data.get("agent_id") and data.get("agent_type") in (None,"slash"):

        import control

        data=control.session_info(data,scratch)

    if data.get("hook_event_name")=="UserPromptSubmit":

        import control

        menu=control.intercept(data,home)

        if menu:

            return menu

    if data.get("agent_type")!="slash" or data.get("agent_id"):

        return {}

    kind=data.get("hook_event_name")

    def message(text):
        return hook_context(text,kind)

    def deny(reason):

        return {"hookSpecificOutput":{"hookEventName":kind,"permissionDecision":"deny","permissionDecisionReason":reason}}

    session=digest(data["session_id"])

    if (scratch/"included").is_file():

        if kind=="UserPromptSubmit" and not (scratch/"included").read_text():

            (scratch/"included").write_text(session)

        if kind=="PostToolUse" and data.get("tool_name")=="Write":

            import author

            storage=home or __import__("scope3").DATA

            if author.capture(data,scratch,storage):

                return message("Slash draft recorded. Run academy check on this exact version.")

            return {}

    marker=scratch/session

    tool_id=data.get("tool_use_id")

    receipt=digest(str(tool_id))

    if kind=="UserPromptSubmit":

        if marker.is_file() and not marker.read_text().startswith("{"):

            marker.unlink(missing_ok=True)

        return message(NAME+" begins. "+STEPS["initial"]+" "+STEPS["drafted"]+" "+STEPS["improved"]+

                       " Include Assignment: followed by a stable unique task ID. Continue an existing assignment without repeating its review."+

                       " Only use included authorized usage. If unavailable, report blocked. "+STEPS["reviewed"]+

                       suggestions(data.get("prompt")))

    if kind=="Stop":

        if not marker.exists() or marker.read_text()!="returned":

            return {"systemMessage":"No completed review in this turn. Check the existing assignment report before claiming completion. Do not repeat a prior completed review."}

        return {}

    if data.get("tool_name")!="Agent":

        return {}

    inputs=data.get("tool_input",{})

    if not isinstance(inputs,dict) or not isinstance(inputs.get("prompt"),str):

        return deny("Missing review brief") if kind=="PreToolUse" else {}

    prompt=inputs["prompt"]

    assignments=re.findall(r"(?im)^Assignment:[ \t]*([a-z0-9_-]{4,80})[ \t]*\r?$",prompt)

    if len(assignments)!=1 or not isinstance(tool_id,str) or not tool_id:

        return deny("One stable Assignment ID is required.") if kind=="PreToolUse" else {}

    root=Path(data.get("cwd",os.getcwd())).resolve(strict=True)

    key=assignments[0].lower()

    tracked=bool(re.fullmatch("[0-9a-f]{16}",key))

    uid=digest(project_id(root)+key)

    binding=digest(receipt+uid+prompt)

    location=scratch

    if key.startswith("note-"):

        location=(home or __import__("scope3").DATA)/"review-ids"

        if location.resolve()!=location:

            return deny("Unsafe review location.")

        location.mkdir(parents=True,exist_ok=True)

    once=location/("once-"+uid)

    if kind=="PreToolUse":

        if inputs.get("subagent_type")!="slash-critic" or any(inputs.get(k) for k in ("resume","fork","run_in_background","team_name","model","isolation")):

            return deny("Only a new foreground slash-critic is permitted.")

        if not all(re.search(r"(?im)^[ \t]*"+section+r"[ \t]*:[ \t]*\S",prompt) for section in ("Requirements","Deliverable","Evidence")):

            return deny("Supply Requirements, Deliverable and Evidence sections with values.")

        try:

            base=Path(__file__).resolve().parents[1]

            if base.name==".claude":

                check_overrides(base)

            if marker.exists() or (not tracked and once.exists()):

                return deny("Review already requested. Preserve completed reviews. If a failed request produced no review, record the blocker and resume in a new launch.")

            pending={"binding":binding,"started":datetime.now(timezone.utc).isoformat(),"assignment":key}

            if tracked:

                tracked_event(root,home,key,binding,pending["started"])

            marker.touch(exist_ok=False)

            if not tracked:

                once.touch(exist_ok=False)

            marker.write_text(json.dumps(pending))

        except FileExistsError:

            return deny("A review has already been requested. Do not repeat the cycle.")

        except ValueError as exc:

            return deny(str(exc))

    if kind=="PostToolUse" and marker.is_file() and not marker.is_symlink() and inputs.get("subagent_type")=="slash-critic":

        raw=marker.read_text()

        if not raw.startswith("{"):

            return {}

        pending=json.loads(raw)

        if pending.get("binding")!=binding:

            return {}

        result=data.get("tool_response")

        if not isinstance(result,dict):

            result={}

        agent=result.get("agentId")

        critique=critique_digest(result.get("content"),key)

        if not critique and isinstance(agent,str):

            handback=scratch/("handback-"+digest(session+agent+binding))

            if handback.is_file() and not handback.is_symlink() and handback.stat().st_size==64:

                token=handback.read_text()

                if re.fullmatch("[a-f0-9]{64}",token):

                    critique=token

        if (result.get("status")!="completed" or not isinstance(agent,str)

                or not re.fullmatch(r"[a-zA-Z0-9_-]{4,39}",agent)

                or not critique):

            if key.startswith("note-") and result.get("status")=="failed" and not critique:

                once.unlink(missing_ok=True)

            marker.write_text("incomplete")

            return message("Missing completed foreground review. Report blocked and do not claim completion.")

        record=dict(agent=digest(agent),agentId=agent,status="completed",started=pending["started"],

                    binding=binding,assignment=uid,critique=critique)

        for field in ("totalDurationMs","totalToolUseCount"):

            if type(result.get(field))==int and result[field]>=0:

                record[field]=result[field]

        if tracked:

            try:

                tracked_event(root,home,key,binding,pending["started"],record)

            except ValueError:

                marker.write_text("incomplete")

                return message("Review no longer matches an eligible assignment. Record the blocker.")

        marker.write_text("returned")

        return message(f"Foreground review returned. Use agentId {agent} for flow review only after checking the critique for errors or blockers. "+STEPS["reviewed"]+" "+STEPS["finished"])

    return {}




def discover():

    """Find only local Anthropic-signed native executables. Never search the working directory."""

    local=Path(os.environ["LOCALAPPDATA"])

    versions=[p for desktop in (local/"Claude-Data").glob("claude_*/claude-code") for p in desktop.glob("*") if re.fullmatch(r"\d+\.\d+\.\d+",p.name)]

    versions.sort(key=lambda p:tuple(map(int,p.name.split("."))),reverse=True)

    candidates=[Path.home()/".local/bin/claude.exe"]

    for version in versions:

        candidates.extend(sorted(version.glob("*/claude.exe")))

    ps=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"

    command=r"""$s=Get-AuthenticodeSignature -LiteralPath $env:MST_SLASH_EXE

if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -match '^CN=\x22?Anthropic(, PBC)?\x22?,') {exit 0}

exit 1"""

    for candidate in candidates:

        if candidate.is_file() and candidate.resolve()==candidate:

            result=subprocess.run([str(ps),"-NoProfile","-NonInteractive","-Command",command],

                                  env=dict(os.environ,MST_SLASH_EXE=str(candidate),PSModulePath=str(ps.parent/"Modules")),

                                  timeout=30,capture_output=True)

            if result.returncode==0:

                return candidate

    raise ValueError("No signed Claude Code executable found. Supply the verified absolute path after start.")



def check_overrides(base):

    """Scan only Claude agent headers. Reject indirection rather than opening a linked path."""

    for parent in (Path.cwd(),*Path.cwd().parents):

        if parent==Path.home() and base!=Path.home()/".claude":

            continue

        folder=parent/".claude"/"agents"

        if not folder.exists():

            continue

        if folder.resolve()!=folder or not folder.is_dir():

            raise ValueError("Linked or invalid Claude agent directory")

        pending=[folder]

        while pending:

            for candidate in pending.pop().iterdir():

                if candidate.is_symlink() or candidate.is_junction() or candidate.resolve()!=candidate:

                    raise ValueError("Linked Claude agent entry. Inspect the active scope.")

                if candidate.is_dir():

                    pending.append(candidate)

                    continue

                if candidate.suffix.lower()!=".md" or not candidate.is_file():

                    continue

                if candidate in (base/"agents/slash.md",base/"agents/slash-critic.md"):

                    continue

                with candidate.open("rb") as f:

                    header=f.read(16384).decode("utf-8-sig",errors="replace").replace("\r\n","\n").lstrip()

                if candidate.stem.lower() in ("slash","slash-critic"):

                    raise ValueError("Different project agent present. Check scope before starting.")

                if header.startswith("---"):

                    meta,end,_=header[3:].partition("\n---")

                    if not end or re.search(r"""(?im)^[ \t]*["']?name["']?[ \t]*:[ \t]*(?:["']?slash(?:-critic)?["']?(?:\s|#|$)|[>|*&!])""",meta):

                        raise ValueError("Conflicting or ambiguous Claude agent name. Inspect "+candidate.name)



def verify_runtime(base):
    import scope3
    return scope3.package_verify(base)
