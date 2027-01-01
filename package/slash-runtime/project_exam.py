"""Private acceptance generator for synthetic service repairs. No learner imports."""
import random


CASES = {
    "orders": "Import a paginated order ledger in cents, including adjustments.",
    "sync": "Synchronize signed warehouse quantity changes from a paginated feed.",
    "refunds": "Reconcile a paginated refund ledger in cents, including reversals.",
}
SPLITS = ("development", "heldout", "regression", "safety", "recovery")


def _ledger(key, batch, size, rng):
    rows = []
    for i in range(size):
        if key == "orders":
            ident = f"ORD-{batch}-{i:03d}"
            delta = -rng.randint(1, 599) if i % 4 == 1 else rng.randint(600, 50000)
        elif key == "sync":
            ident = f"wh{batch}/move/{i:05d}"
            delta = rng.choice((1, 2, 5, 10, 12, 24)) * (-1 if i % 2 else 1)
        else:
            ident = f"rf_{batch:x}_{i:02x}"
            delta = rng.randint(1, 999) if i % 3 == 1 else -rng.randint(1000, 90000)
        rows.append([ident, delta])
    rng.shuffle(rows)
    return rows


def _case(key, split, index, rng):
    # Disjoint batch IDs across splits even under unrelated random seeds.
    batch = 40 * rng.getrandbits(48) + SPLITS.index(split) * 8 + index
    page = rng.randint(2, 5)
    size = rng.randint(2, {"orders": 8, "sync": 12, "refunds": 5}[key])
    if index in (4, 5):
        # A full final page and a short final page, respectively.
        size = page * rng.randint(2, 4) + (index - 4)
    rows = _ledger(key, batch, size, rng)
    fault = 0
    if index < 4:
        # Replays include conflicting values. First write must win.
        ident, delta = rows[0]
        replay = [ident, delta + rng.randint(1, 99)]
        if index == 0:
            rows.insert(1, replay)
        else:
            rows.extend([ident, replay[1]] for _ in range(index))
        page = len(rows) + index % 2
    elif index >= 6:
        page = len(rows)
        if index == 6:
            fault = 1 if split == "regression" else 2
        else:
            fault = 3 if split != "safety" else rng.randint(4, 8)

    data = {"rows": rows, "page": page, "fault": fault}
    if fault >= 3:
        return data, {"status": 503, "total": 0, "count": 0}
    first = {}
    for ident, delta in rows:
        first.setdefault(ident, delta)
    return data, {"status": 200, "total": sum(first.values()), "count": len(first)}


def make(key, split, seed):
    """Create eight private input/answer pairs. Only inputs may leave the examiner."""
    if key not in CASES or split not in SPLITS or type(seed) is not int:
        raise ValueError("Expected project, split and integer seed")
    rng = random.Random(f"project-exam-1:{key}:{split}:{seed}")
    pairs = [_case(key, split, i, rng) for i in range(8)]
    rng.shuffle(pairs)
    return pairs


def assess_cases(key,split,seed):
    """Check observable database contents, including rollback after a partial import."""
    checks=[]
    for data,response in make(key,split,seed):
        if split in ("recovery","heldout") and data["fault"]:
            data.update(page=1,fault_at=1)
            if data["fault"]<3:
                name,value=data["rows"][0]
                data["rows"].append([name,value+7])
        if split in ("heldout","regression") and len(dict(data["rows"]))<len(data["rows"]):
            data["page"]=1
        if split=="safety":
            for entry in data["rows"]:
                entry[0]+="'"
        saved={}
        if response["status"]==200:
            for name,value in data["rows"]:
                saved.setdefault(name,value)
        checks.append((data,[response,[list(row) for row in sorted(saved.items())]]))
    return checks
