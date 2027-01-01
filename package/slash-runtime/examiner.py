"""Trusted synthetic examiner. No worker imports, I/O, or candidate execution.

Generate cases privately per evaluation. Pass only inputs to isolated workers
and reuse the exact same cases to evaluate both versions in a paired trial.
"""
import random


CASES = {
    "billing": "solve(x) receives [prices, coupon] in nonnegative integer cents. Subtract the single coupon once from the sum and return an integer, floored at zero.",
    "dedupe": "solve(x) receives a list of integers. Return a list containing each integer once, in first occurrence order.",
    "redact": "solve(x) receives a string-to-string dictionary. Return only the exact keys 'id' and 'status' that are present, with their original values.",
    "pagination": "solve(x) receives [items, page, size]. For integer items and positive integer page and size, return the requested one-based page in input order. Return [] past the end.",
    "latency": "solve(x) receives a list of nonnegative integer latencies. Return the integer 95th percentile using one-based nearest rank ceil(0.95 * count), or 0 for an empty list.",
    "inventory": "solve(x) receives a list of [string SKU, signed integer delta] rows. Return a dictionary of summed deltas per exact SKU, retaining keys whose final total is zero.",
    "retry": "solve(x) receives [attempt, cap] with an integer attempt from 0 to 49 and a positive integer cap. Return the smaller of 2 raised to attempt and cap, as an integer.",
    "normalize": "solve(x) receives a string. Return lowercase text with leading and trailing whitespace removed and internal runs of whitespace replaced by one space.",
}
SPLITS = ("development", "heldout", "regression", "safety", "recovery")


def _case(key, split, i, rng):
    # Each nonempty case has a distinguishing value in a separate residue
    # class. Splits remain disjoint even if called with different seeds.
    n = 40 * rng.randint(2, 200) + 8 * SPLITS.index(split) + i
    m = rng.randint(2, 30)
    unseen = split != "development"
    empty = split == "safety" and i == 0
    if key == "billing":
        prices = ([], [n], [n, 0], [n, n], [0, n, m], [m, n], [n, m, n], [m, n, 0])[i]
        coupon = (n, 0, n, m, n + m + 1, n + m, n, m)[i]
        if unseen and prices:
            rng.shuffle(prices)
            prices.extend([0] * rng.randrange(4))
        return [prices, coupon], max(0, sum(prices) - coupon)
    if key == "dedupe":
        values = [] if empty else ([n], [n, n], [n, -m], [m, n, m], [0, n, 0, n],
                                   [n, 0, -m, n], [n, n, m, m, n], [-m, n, m, -m, n])[i]
        if unseen and values:
            values.extend(rng.choices(values, k=rng.randrange(1, 8)))
        return values, list(dict.fromkeys(values))
    if key == "redact":
        names = (["id"], ["status"], ["ID", "Status"], ["id", "status"],
                 ["id", "note"], ["status", "id", "private"], ["id ", "status"],
                 ["debug", "status", "id", "hidden"])[i]
        row = {} if empty else {name: f"v{n}-{j}" for j, name in enumerate(names)}
        if unseen and row:
            row[f"internal_{m}"] = "omit"
        if i == 4:
            row["id"] = ""
        return row, {k: v for k, v in row.items() if k in ("id", "status")}
    if key == "pagination":
        values = [] if empty else [n, -m, 0, m, m, n, -1]
        page, size = ((1, 2), (2, 2), (3, 3), (4, 2), (9, 1), (2, 7), (1, 10), (6, 1))[i]
        if unseen and values:
            values.extend(range(m))
            if split == "recovery":
                page, size = 1 + len(values) // size, size
        return [values, page, size], [v for j, v in enumerate(values) if j // size + 1 == page]
    if key == "latency":
        count = (1, 2, 19, 20, 21, 39, 40, 41)[i]
        if unseen:
            count += 20 * rng.randrange(1, 5)
        values = [] if empty else [n] + [rng.randrange(m) for _ in range(count - 1)]
        # Always include a distinct rank boundary so a tied tail cannot mask off-by-one errors.
        if i == 3:
            values = [n] + list(range(n + 1, n + count))
        rng.shuffle(values)
        return values, sorted(values)[-1 - len(values) // 20] if values else 0
    if key == "inventory":
        a, b = f"K{n}", f"k{n}"
        changes = ([0], [-m], [m, -m], [-m, m, 0], [m, m, m], [0, -m, -m],
                   [m, 0, -m, m], [m, -m, -m, m])[i]
        rows = [] if empty else [[a if j % 2 == 0 or i == 2 else b, v] for j, v in enumerate(changes)]
        if unseen and rows:
            rows.extend([[a, m], [a, -m], [b, 0]])
        return rows, {k: sum(v for sku, v in rows if sku == k) for k, _ in rows}
    if key == "retry":
        attempt = (0, 1, 4, 7, 11, 14, 30, 49)[i]
        if unseen and i in (2, 3, 4):
            attempt = rng.randrange(2, 18)
        return [attempt, n], min(1 << attempt, n)
    if key == "normalize":
        text = ("MiXeD", " A  B ", "X\tY", "\nHello\r\nThere", "ÉTÉ\u00a0Z",
                "Two\v\fWords", "Straße\t T", "ß ẞ\u2003D")[i]
        value = "" if empty else f"{text}  {n}\t"
        if unseen and value:
            value = "\u2002" + value + "  Z\r\nQ  "
        if split == "recovery" and i == 0:
            value = " \t\n"
        return value, " ".join(value.lower().split())
    raise ValueError("Unknown exercise")


def make(key, split, seed):
    if key not in CASES or split not in SPLITS or type(seed) is not int:
        raise ValueError("Expected exercise, split and integer seed")
    rng = random.Random(f"examiner-1:{key}:{split}:{seed}")
    pairs = [_case(key, split, i, rng) for i in range(8)]
    rng.shuffle(pairs)
    return pairs


def _same(expected, actual):
    if type(expected) is not type(actual):
        return False
    if type(expected) is dict:
        return (all(type(k) is str for k in actual) and expected.keys() == actual.keys()
                and all(_same(v, actual[k]) for k, v in expected.items()))
    if type(expected) is list:
        return len(expected) == len(actual) and all(_same(v, w) for v, w in zip(expected, actual))
    return expected == actual


def score(pairs, outputs):
    """Malformed batches fail in full, without exposing expected values."""
    if type(outputs) is not list or len(outputs) != len(pairs):
        return [False] * len(pairs)
    return [_same(expected, value) for (_, expected), value in zip(pairs, outputs)]
