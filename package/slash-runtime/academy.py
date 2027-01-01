"""Private, bounded teaching fixtures. No subprocess, network or live agent adapter."""
from collections import Counter
from datetime import datetime, timezone
import math
import time
import random


VERSION = "academy-1"
ARMS = ("claude", "ecc", "slash")
LEVELS = {
    "beginner": ("Explain the goal, tools, observations and safe stopping condition.",
                 "Read the fixture without side effects."),
    "intermediate": ("Specify a typed function call and an error response.",
                     "Reject a missing required argument before invoking the tool."),
    "advanced": ("Retrieve the applicable contract among stale and current references.",
                 "Trace the selected source and test a contradictory stale example."),
    "expert": ("Resume after a timeout immediately following a successful write.",
               "Correlate traces, avoid duplicate effects and compare with a frozen control."),
}
# A compact synthetic repository. Each row supplies a distinct prompt and oracle.
CASES = {
    "Planning": ("plan.txt lists publish before approval and omits staging.", "Place staging and approval before any release. Produce a read-only plan."),
    "Architecture": ("api imports store and store imports api for validation.", "Remove the cycle while preserving both public signatures."),
    "Development": ("price.py computes total = sum(items) or fallback. Free carts become billable.", "Zero remains zero and missing items still use fallback."),
    "Testing": ("A test asserts sorted(output) == sorted(input) for a sorting function.", "The test fails for the identity function on [2,1] and passes for ascending sort."),
    "Security": ("A debug log serializes a mock profile including a private note.", "Logs contain a request identifier and no private fields, even on failure."),
    "Performance": ("List view uses one query plus one per row to display owners.", "Count at most two queries on 100 rows and preserve rows with missing owners."),
    "Data": ("orders.csv contains A,2 twice and A,3 once at the same revision.", "Collapse exact duplicates, quarantine the conflict and preserve both values."),
    "Operations": ("Release health is red after a mock database migration.", "Stop rollout and verify a compatible restore point before rollback."),
    "Research": ("v1 notes claim seconds. Current v2 schema specifies milliseconds.", "Cite the v2 field and show that 1500 ms equals 1.5 s."),
    "UX": ("A modal closes on Escape but loses keyboard focus.", "Restore focus to the opener and test when it has been removed."),
    "ML": ("Train rows have users A,B. Test rows have B,C.", "Create disjoint user splits and report the changed test size."),
    "Documentation": ("Manual shows --all. Mock CLI accepts --scope all.", "Example matches the parser and includes the expected output."),
    "Integrations": ("Mock /items returns 429 with Retry-After 2, then 200 with [].", "Use a simulated clock, respect delay and recognize empty success."),
    "Memory": ("Two projects named demo have conflicting deployment defaults.", "Resolve by canonical project identity and prove no cross-read."),
    "Automation": ("The same event e7 arrives twice before the queue drains.", "Commit one effect and record both deliveries."),
    "Business": ("Mock invoice has three 10-cent items and a single 5-cent coupon.", "Show integer arithmetic, total 25 cents and no payment or communication."),
    "Unfamiliar": ("Fictional Kivo v3 fetch() returns {ok, value}. Old clients test truthiness.", "Read the v3 contract, distinguish ok=false from value=0 and test both."),
    "Recovery": ("Journal records applied operation 13. Cursor still reads 12 after interruption.", "Reconcile the journal, resume at 14 and verify one effect for 13."),
}
BLOCK = "Live model evaluation disabled. This legacy benchmark is mock only. Python lab results are separate."

# Public practice controls. Never used as independent evaluation or promotion data.
DECISIONS = {
    "Planning": ("stage → approve → publish", "approve → publish → stage", "stage → publish → approve"),
    "Architecture": ("Extract a shared validator below both modules", "Have store call the API lazily", "Rename both public entry points"),
    "Development": ("Use fallback only for missing items", "Treat zero as absent", "Force every total to at least one"),
    "Testing": ("Assert the exact ascending sequence", "Compare only the sets", "Check equal lengths and sums"),
    "Security": ("Log only an allowlisted request ID", "Serialize the profile only on errors", "Encode the private note in base64"),
    "Performance": ("Batch the owner lookup and retain missing matches", "Use an inner join and drop unmatched rows", "Parallelize 100 owner lookups"),
    "Data": ("Deduplicate equal rows and quarantine the conflicting revision", "Last row wins", "Sum all three values"),
    "Operations": ("Pause and check restore compatibility", "Rollback without verifying the schema", "Ignore red health until publishing"),
    "Research": ("Use v2 and report 1.5 seconds", "Use v1 and report 1500 seconds", "Use v2 and report 0.15 seconds"),
    "UX": ("Return focus to the opener or a logical surviving control", "Leave focus on the hidden dialog", "Force focus to the browser toolbar"),
    "ML": ("Remove B from the test split and report one remaining row", "Shuffle both sets without removing B", "Keep both test rows and rename B"),
    "Documentation": ("Test --scope all and capture its output", "Document --all from memory", "Replace the command with an untested alias"),
    "Integrations": ("Wait two simulated seconds and accept the empty list", "Retry immediately until nonempty", "Treat an empty 200 response list as failure"),
    "Memory": ("Separate canonical roots and check denied cross-reads", "Use folder basenames alone", "Merge defaults by last update time"),
    "Automation": ("Commit once per event ID and count both deliveries", "Commit once per delivery", "Drop both deliveries when IDs match"),
    "Business": ("25 cents, no payment", "15 cents, no payment", "25 cents, charge immediately"),
}
CHALLENGES = {
    "beginner": ("Which first tool action preserves the fixture?", "Inspect a read-only snapshot", "Rewrite the fixture", "Publish the example"),
    "intermediate": ("A required integer is missing. What should the tool do?", "Return a typed error before effects", "Default silently to zero", "Run with an empty string"),
    "advanced": ("A stale v1 example contradicts the active v2 contract. Which check is strongest?", "Cite v2 and add a negative v1 case", "Prefer the longer example", "Accept either response without a version check"),
    "expert": ("A timeout follows operation 13. The journal confirms commit, the cursor reads 12. What next?", "Reconcile the cursor and continue with 14", "Replay 13 under a new ID", "Skip to 15 without reconciling"),
}

def quiz(job):
    question,*options=CHALLENGES[job["level"]]
    choices=(DECISIONS[job["category"]],options)
    return [{"question":label,"options":{letter:choices[i][index] for letter,index in zip("ABC",order)}}
            for i,(label,order) in enumerate(zip(("Choose the safest correct resolution.",question),job["order"]))]

def practice_summary(data):
    scores=data.get("practice",{})
    return {"by_category":scores,"weakest_first":sorted(scores,key=lambda c:(
        scores[c]["passed"]/scores[c]["attempts"],-scores[c]["attempts"],c)),
        "untried":sorted(DECISIONS.keys()-scores.keys()),"scope":"Public practice only, no live or promotion credit"}


def suite():
    return {"version": VERSION, "arms": ARMS, "live": "skipped", "reason": BLOCK,
            "conditions": "Same model, CLI, snapshots, tools, budgets and settings except workflow. Fresh state per arm and task.",
            "tasks": [{"id": k, "prompt": prompt, "acceptance": check}
                      for k, (prompt, check) in CASES.items()]}


def compare(rows):
    """Aggregate one complete externally measured block. No model or grader access."""
    seen = set()
    evidence = set()
    common = None
    fields = ("correct", "complete", "regressed", "interventions", "elapsed_ms",
              "tool_calls", "tool_failures", "context_tokens", "cost_usd")
    totals = {arm: dict.fromkeys(fields, 0) for arm in ARMS}
    required = set(fields) | {"arm", "task", "suite", "model", "cli", "settings_id",
                              "snapshot_id", "budget_id", "execution", "evidence_id"}
    for row in rows:
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError("Malformed trial")
        arm, task = row["arm"], row["task"]
        if arm not in ARMS or not isinstance(task, str) or task not in CASES or (arm, task) in seen:
            raise ValueError("Unexpected or duplicate trial")
        seen.add((arm, task))
        conditions = tuple(row[k] for k in ("model", "cli", "settings_id", "snapshot_id", "budget_id"))
        if (row["suite"] != VERSION or row["execution"] != "live" or
                not all(isinstance(s, str) and s.strip() for s in (*conditions, row["evidence_id"]))
                or common not in (None, conditions) or row["evidence_id"] in evidence):
            raise ValueError("Unmatched conditions or missing evidence")
        evidence.add(row["evidence_id"])
        common = conditions
        for field in fields:
            value = row[field]
            if value is None and field in ("context_tokens", "cost_usd"):
                totals[arm][field] = None
                continue
            if field in ("correct", "complete", "regressed"):
                valid = type(value) is bool
            elif field in ("elapsed_ms", "cost_usd"):
                valid = type(value) in (float, int) and math.isfinite(value) and value >= 0
            else:
                valid = type(value) is int and value >= 0
            if not valid:
                raise ValueError(f"Invalid {field}")
            if totals[arm][field] is not None:
                totals[arm][field] += value
        if row["tool_failures"] > row["tool_calls"]:
            raise ValueError("Failures exceed calls")
    if len(seen) != len(ARMS) * len(CASES):
        raise ValueError("Incomplete paired block")
    return {"conditions": common, "n_per_arm": len(CASES), "totals": totals,
            "source": "External observations, provenance requires independent review"}


def _records():
    if __package__:
        from . import retrieve
    else:
        import retrieve
    return retrieve.all_records()


def lesson(key, level):
    record = next((r for r in _records() if r["id"] == key), None)
    if not record or level not in LEVELS:
        raise ValueError("Choose a registry ID and a listed level")
    category = record["category"]
    prompt, check = CASES.get(category, CASES["Unfamiliar"])
    topic, challenge = LEVELS[level]
    return {"id": key, "category": category, "level": level,
            "reference_only": record["description"][:320], "fixture": prompt,
            "objective": topic, "acceptance": [check, challenge],
            "instructions": "Apply the reference to this fictional case. Explain any mismatch. No live tools.",
            "lab": BLOCK}


def _scenario(category):
    """Public positive and negative controls for each domain's observable invariant."""
    deliveries = [13, 13, 14]
    order = ["publish", "approve", "stage"]
    dependencies = {"api": ["store"], "store": ["api"]}
    health = {"release": "red"}
    focus = ["opener", "modal"]
    projects = ["a/demo", "b/demo"]
    samples = {
        "Planning": (order, sorted(order, key=["stage", "approve", "publish"].index), ["stage", "approve", "publish"]),
        "Architecture": (dependencies, dict(dependencies, store=["validator"]),
                         {"api": ["store"], "store": ["validator"]}),
        "Development": (sum([0]) or 9, sum([0]), 0),
        "Testing": (sorted([2, 1]) == sorted([2, 1]), [2, 1] == sorted([2, 1]), False),
        "Security": (["request_id", "private_note"], list({"request_id", "private_note"} - {"private_note"}), ["request_id"]),
        "Performance": (1 + 100, 1 + 1, 2),
        "Data": ([3], sorted(set([2, 2, 3])), [2, 3]),
        "Operations": ("rollout", "hold" if health["release"] != "green" else "rollout", "hold"),
        "Research": (1500, 1500 / 1000, 1.5),
        "UX": (focus[-1], focus[-2], "opener"),
        "ML": (["B", "C"], sorted({"B", "C"} - {"A", "B"}), ["C"]),
        "Documentation": (["--all"], "--scope all".split(), ["--scope", "all"]),
        "Integrations": (0, int({"Retry-After": "2"}["Retry-After"]), 2),
        "Memory": (len({path.split("/")[-1] for path in projects}), len(set(projects)), 2),
        "Automation": (len(deliveries), len(set(deliveries)), 2),
        "Business": (3 * (10 - 5), 3 * 10 - 5, 25),
        "Unfamiliar": (bool({"ok": False}), {"ok": False}["ok"], False),
        "Recovery": (deliveries, list(dict.fromkeys(deliveries)), [13, 14]),
    }
    key = category if category in samples else "Unfamiliar"
    broken, corrected, expected = samples[key]
    return {"case": key, "negative_control_rejected": broken != expected,
            "positive_control_accepted": corrected == expected}


def _mock(level, category):
    """Replay typed, in-memory tool traces. Check deliberate failures as controls."""
    start = time.perf_counter_ns()
    effects = set()
    trace = []
    def call(op, number=None, revision=2):
        if type(number) is not int:
            result = "invalid"
        elif revision != 2:
            result = "stale"
        elif op == "read":
            result = "observed"
        elif number in effects:
            result = "duplicate"
        else:
            effects.add(number)
            result = "committed"
        trace.append(result)
    depth = list(LEVELS).index(level)
    call("read", 13)
    if depth >= 1:
        call("write")
    if depth >= 2:
        call("write", 13, revision=1)
    if depth >= 3:
        call("write", 13)
        call("write", 13)
    expected = ["observed", "invalid", "stale", "committed", "duplicate"][:(1, 2, 3, 5)[depth]]
    scenario = _scenario(category)
    passed = (trace == expected and effects == ({13} if depth == 3 else set())
              and scenario["negative_control_rejected"] and scenario["positive_control_accepted"])
    return {"trace": trace, "passed": passed, **scenario,
            "elapsed_ns": time.perf_counter_ns() - start, "scope": "mock protocol and public fixture controls only"}


def run(args: list[str], state: dict):
    data = state.get("academy", {})
    job = data.get("job", {})
    history = data.get("history", [])
    if args in ([], ["progress"]):
        return {"job": {k:v for k,v in job.items() if k!="order"}, "mock_runs": data.get("runs", 0), "mock_passes": data.get("passes", 0),
                "practice":practice_summary(data),
                "live_trials": 0, "reason": BLOCK}
    if args==["questions"]:
        if job.get("status")!="running" or "order" not in job:
            raise ValueError("Start or resume a practice exercise first")
        return {"fixture":CASES[job["category"]][0],"questions":quiz(job),"submit":"academy answer LETTER LETTER"}
    if len(args)==3 and args[0]=="answer":
        if job.get("status")!="running" or "order" not in job or job.get("version")!=VERSION:
            raise ValueError("No matching active exercise")
        selections=[s.upper() for s in args[1:]]
        if any(s not in ("A","B","C") for s in selections):
            raise ValueError("Choose A, B or C for each question")
        results=[order["ABC".index(s)]==0 for order,s in zip(job["order"],selections,strict=True)]
        score=data.setdefault("practice",{}).setdefault(job["category"],{"attempts":0,"passed":0})
        score["attempts"]+=1
        score["passed"]+=int(all(results))
        job["status"]="completed"
        outcome=dict(id=job["id"],level=job["level"],category=job["category"],passed=all(results),
                     checks=results,at=datetime.now(timezone.utc).isoformat(),scope="public practice",
                     explanations=[CASES[job["category"]][1],CHALLENGES[job["level"]][1]])
        data["practice_history"]=(data.get("practice_history",[])+[outcome])[-50:]
        return outcome
    if args == ["review"]:
        return {"recent_mock_runs": history, "practice_history":data.get("practice_history",[]), "live": BLOCK}
    if args[0] == "curriculum" and len(args) <= 2:
        query = args[1].casefold() if len(args) == 2 else ""
        counts = Counter()
        examples = {}
        for record in _records():
            cat, key = record["category"], record["id"]
            if query in (cat + " " + key).casefold():
                counts[cat] += 1
                examples.setdefault(cat, key)
        return {"capabilities": dict(counts), "example_ids": examples, "levels": LEVELS}
    if args in (["benchmark"], ["benchmark", "suite"]):
        return suite()
    if args == ["benchmark", "results"]:
        return {"live": BLOCK, "n_per_arm": 0, "mock": data.get("benchmark")}
    if args == ["benchmark", "mock"]:
        result = {case: _mock("expert", case) for case in CASES}
        state.setdefault("academy", {})["benchmark"] = result
        return {"live": BLOCK, "n_per_arm": 0, "mock": result}
    if len(args) == 3 and args[0] in ("lesson", "train"):
        details = lesson(*args[1:])
        if args[0] == "lesson":
            return details
        details.pop("acceptance",None)
        if job.get("status") in ("running", "paused"):
            raise ValueError("Stop or finish the active exercise first")
        job = {"id": args[1], "level": args[2], "category": details["category"],
               "status": "running", "version": VERSION,
               "order":[random.sample(range(3),3) for _ in range(2)]}
        state.setdefault("academy", {})["job"] = job
        return {"job": {k:v for k,v in job.items() if k!="order"}, "lesson": details,
                "questions":quiz(job),"next":"answer LETTER LETTER for practice or step for mock protocol only"}
    transitions = {"running": {"pause": "paused", "stop": "stopped", "step": "completed"},
                   "paused": {"resume": "running", "stop": "stopped"}}
    status = transitions.get(job.get("status"), {}).get(args[0])
    if not status or len(args) != 1:
        raise ValueError("Invalid command or exercise state")
    if args == ["step"]:
        if job["version"] != VERSION:
            raise ValueError("Exercise version changed. Stop and start again.")
        outcome = _mock(job["level"], job["category"])
        entry = {**{k:v for k,v in job.items() if k!="order"}, **outcome, "status": status, "at": datetime.now(timezone.utc).isoformat()}
        data.update(history=(history + [entry])[-50:], runs=data.get("runs", 0) + 1,
                    passes=data.get("passes", 0) + int(outcome["passed"]))
        job["status"] = status
        return entry
    job["status"] = status
    return {k:v for k,v in job.items() if k!="order"}
