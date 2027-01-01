"""Host-only synthetic cases for the Slash-written Python track."""
import random


SPLITS = ("development", "heldout", "regression", "safety", "recovery")
CONTRACT = {
    "windows": (
        "Implement solve(x). x['events'] contains [integer timestamp, signed integer amount] "
        "pairs in arbitrary order. Group by floor(timestamp / x['size']) for positive integer "
        "size. Return a dictionary from decimal string bucket indices to integer sums. Count "
        "every event, keep zero totals, omit unobserved buckets and handle negative timestamps."
    ),
    "coverage": (
        "Implement solve(x). x['ranges'] contains unordered integer [start, end] pairs "
        "representing half-open intervals. Ignore pairs where start >= end. Return a list of "
        "[start, end] pairs sorted by start representing their union. Merge all overlapping "
        "or touching intervals, including nested and transitive chains."
    ),
    "stream": (
        "Implement solve(x) where x is {}. Use injected fetch(offset), starting at 0. A reply "
        "is {'status': 503} or {'status': 200, 'events': [[string ID, integer delta], ...], "
        "'next': next offset or None}. Allow up to three attempts per page, including the "
        "initial call. Keep the first delta for each exact ID across the entire stream. "
        "Injected save(id, amount) inserts or replaces a SQLite row. Compute your own summary. "
        "After the last page call finish(True) to commit and return {'status': 200, "
        "'total': sum of kept deltas, 'count': number of distinct IDs}. On exhaustion call "
        "finish(False) to roll back all writes and return {'status': 503, 'total': 0, 'count': 0}."
    ),
}


def _windows(i, marker, rng, split):
    width = marker
    amount = rng.randint(1, 999)
    boundary = width * rng.randint(2, 8)
    cases = (
        [],
        [[-1, amount], [0, -amount]],
        [[-width, amount], [-width - 1, -amount], [-width + 1, 0]],
        [[boundary, amount], [boundary, amount], [boundary + 1, -2 * amount]],
        [[width - 1, amount], [width, 0], [width + 1, -amount]],
        [[-boundary, 0], [boundary, 0], [-1, 0]],
        [[-boundary - 1, amount], [boundary, amount], [boundary + 1, amount]],
        [[rng.randint(-boundary, boundary), rng.randint(-50, 50)] for _ in range(25)],
    )
    events = cases[i]
    if i == 7 and split != "development":
        # Beyond binary64 precision, integer bucket boundaries still apply.
        large = (2**54 + rng.randrange(100)) * width
        events.extend([[large - 1, 2], [large, -2], [-large - 1, 5], [-large, 3]])
    rng.shuffle(events)
    sums = {}
    for timestamp, value in events:
        key = str(divmod(timestamp, width)[0])
        sums[key] = sums.get(key, 0) + value
    return {"size": width, "events": events}, sums


def _coverage(i, marker, rng, split):
    # Each pattern has minimum coordinate zero, so the shifted minimum identifies the split.
    cases = (
        [[0, 0], [8, 2]],
        [[0, 9], [2, 4], [6, 8], [9, 12]],
        [[0, 2], [4, 6], [2, 4], [6, 7]],
        [[0, 3], [0, 3], [0, 5], [6, 9], [9, 9]],
        [[0, 2], [4, 8], [10, 12], [1, 5], [15, 11]],
        [[0, 8], [2, 6], [7, 11], [10, 14], [1, 2]],
        [[0, 1], [2, 3], [4, 5], [6, 7]],
        [[0, 2]] + [[rng.randrange(40), rng.randrange(40)] for _ in range(16)],
    )
    scale = rng.randint(1, 40)
    origin = marker if i % 2 else -marker
    ranges = [[origin + scale * a, origin + scale * b] for a, b in cases[i]]
    if i == 6 and split != "development":
        ranges += [[-scale, 0], [0, scale], [-scale, scale // 2]]
    rng.shuffle(ranges)
    # Aggregate boundary events before scanning so touching endpoints stay joined.
    changes = {}
    for a, b in ranges:
        if a < b:
            changes[a] = changes.get(a, 0) + 1
            changes[b] = changes.get(b, 0) - 1
    merged = []
    active = 0
    for point in sorted(changes):
        if not active:
            start = point
        active += changes[point]
        if not active:
            merged.append([start, point])
    return {"ranges": ranges}, merged


def _stream(i, marker, rng, split):
    page = rng.randint(1, 5)
    fault = (0, 0, 1, 2, 3, 4, 2, 0)[i]
    offset = page if i in (2, 3, 4, 7) else 0
    length = page * rng.randint(2, 4) + (i % 2)
    rows = [[f"evt-{marker}-{n}", rng.randint(-999, 999)] for n in range(length)]
    rng.shuffle(rows)
    if i != 0:
        rows[page] = [rows[0][0], rows[0][1] + 1]
    if i == 7:
        rows.extend([[f"A'{marker}", 0], [f"a'{marker}", -7]])
        if split != "development":
            rows.extend([[rows[0][0], -1234], [f" {marker}", 1], [str(marker), 2]])
    data = {"rows": rows, "page": page, "fault_at": offset, "fault": fault}
    if fault >= 3:
        return data, [{"status": 503, "total": 0, "count": 0}, []]
    first = dict(reversed(rows))
    summary = {"status": 200, "total": sum(first.values()), "count": len(first)}
    return data, [summary, [list(pair) for pair in sorted(first.items())]]


def make(key, split, seed):
    """Reproducible private pairs. Only the inputs go to the sandbox."""
    if key not in CONTRACT or split not in SPLITS or type(seed) is not int:
        raise ValueError("Expected exercise, split and integer seed")
    generator = {"windows": _windows, "coverage": _coverage, "stream": _stream}[key]
    rng = random.Random(f"slash-author-1:{key}:{split}:{seed}")
    pairs = []
    for i in range(8):
        # Reserve a distinct residue for every case and partition, independent of seed.
        marker = 40 * rng.randint(1, 10**8) + 8 * SPLITS.index(split) + i
        pairs.append(generator(i, marker, rng, split))
    rng.shuffle(pairs)
    return pairs


def regression(key,source):
    """Grade the author's own minimal counterexample independently of their implementation."""
    import json
    def fields(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError("Duplicate key")
        return dict(pairs)
    def require(ok):
        if not ok:
            raise ValueError("Malformed regression input")
    def integer(v):
        return type(v) is int and abs(v)<=10**18
    lines=source.splitlines()
    require(len(lines)>1 and lines[1].startswith("# Repro: ") and len(lines[1])<=600)
    x=json.loads(lines[1][9:],object_pairs_hook=fields)
    require(type(x) is dict)
    expected_keys={"windows":{"events","size"},"coverage":{"ranges"},"stream":{"rows","page","fault","fault_at"}}
    require(set(x)==expected_keys[key])
    rows=x[{"windows":"events","coverage":"ranges","stream":"rows"}[key]]
    require(type(rows) is list and 1<=len(rows)<=16)
    for row in rows:
        require(type(row) is list and len(row)==2 and integer(row[1]))
        if key=="stream":
            require(type(row[0]) is str and 0<len(row[0])<=40 and row[0].isascii() and row[0].isprintable())
        else:
            require(integer(row[0]))
    if key=="windows":
        require(integer(x["size"]) and x["size"]>0)
        sums={}
        for t,n in rows:
            bucket=str(t//x["size"])
            sums[bucket]=sums.get(bucket,0)+n
        return x,sums
    if key=="coverage":
        merged=[]
        for a,b in sorted(rows):
            if a>=b:
                continue
            if merged and a<=merged[-1][1]:
                merged[-1][1]=max(b,merged[-1][1])
            else:
                merged.append([a,b])
        return x,merged
    require(all(integer(x[f]) for f in ("page","fault","fault_at")))
    require(0<x["page"]<=16 and 0<=x["fault"]<=5 and 0<=x["fault_at"]<len(rows) and x["fault_at"]%x["page"]==0)
    if x["fault"]>=3:
        return x,[{"status":503,"count":0,"total":0},[]]
    first=dict(reversed(rows))
    return x,[{"status":200,"count":len(first),"total":sum(first.values())},[list(row) for row in sorted(first.items())]]
