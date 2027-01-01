"""User-wide native hook dispatcher; ordinary Claude is inert."""
import json,sys
def main():
    try:d=json.load(sys.stdin.buffer)
    except Exception:print("{}");return
    if not isinstance(d,dict) or d.get("agent_type") not in ("slash","slash-critic"):print("{}");return
    kind=d.get("hook_event_name","")
    try:
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import native
        print(json.dumps(native.handle(d)))
    except Exception:
        if kind=="UserPromptSubmit":print(json.dumps({"decision":"block","reason":"Slash 3 cannot validate its local runtime or session. Reopen or restore the verified installation."}))
        elif kind=="PreToolUse":print(json.dumps({"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Slash 3 runtime verification failed."}}))
        else:print("{}")
if __name__=="__main__":main()
