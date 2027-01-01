"""Slash's finite Python program synthesizer. No grader, test fixtures or answer access."""
import workshop
from itertools import product
from hashlib import sha256

TOPICS={
    "billing":"Coupon arithmetic",
    "dedupe":"Ordered deduplication",
    "redact":"Log privacy",
    "pagination":"API pagination",
    "latency":"Percentiles",
    "inventory":"Stock reconciliation",
    "retry":"Retry backoff",
    "normalize":"Text normalization",
    **workshop.LABELS,
}
KEYWORDS={
    "orders":("ledger","orders","idempotent"),"sync":("sync","warehouse"),"refunds":("refund","refunds"),
    "billing":("coupon","discount"),
    "dedupe":("deduplicate","dedupe","deduplication"),
    "redact":("redact","redaction"),
    "pagination":("pagination","paginate"),
    "latency":("p95","percentile"),
    "inventory":("inventory","sku"),
    "retry":("backoff","retry"),
    "normalize":("whitespace","normalize"),
}

def expressions(key):
    """Enumerate bounded combinations of operators, policies and boundary handling."""
    if key=="billing":
        for aggregate,adjust,limit in product(("sum(x[0])","max(x[0], default=0)"),
                ("{} - x[1]","{} - x[1] * len(x[0])","{} + x[1]"),("{}","max(0, {})")):
            yield limit.format(adjust.format(aggregate))
    elif key=="dedupe":
        for index,order in product(("set(x)","dict.fromkeys(x)","x"),("sorted({})","list({})")):
            yield order.format(index)
    elif key=="redact":
        for projection,fields in product(("not in","in"),("('private',)","('id',)","('status',)","('id', 'status')")):
            yield "{k: v for k, v in x.items() if k "+projection+" "+fields+"}"
    elif key=="pagination":
        for origin,offset in product((0,1),(-1,0,1)):
            start=f"(x[1] - {origin}) * x[2]"
            end=f"(x[1] - {origin} + 1) * x[2] + {offset}"
            yield f"x[0][{start}:{end}]"
    elif key=="latency":
        for add,delta in product((0,50,99),(0,1)):
            yield f"sorted(x)[(95 * len(x) + {add}) // 100 - {delta}] if x else 0"
    elif key=="inventory":
        yield "dict(x)"
        for operation,match,preserve in product(("sum","max","min"),("s == sku","s.lower() == sku.lower()"),(""," if n")):
            yield "{sku: "+operation+"(v for s, v in x if "+match+") for sku, n in x"+preserve+"}"
    elif key=="retry":
        for base,offset,limit in product((2,3),(0,1),("{}","min(x[1], {})","max(x[1], {})")):
            yield limit.format(f"{base} ** (x[0] + {offset})")
    elif key=="normalize":
        for case,spaces in product(("lower","casefold","upper"),("{}.strip()","' '.join({}.split())","' '.join({}.split(' '))")):
            yield spaces.format(f"x.{case}()")
    else:
        raise ValueError("Unknown lab skill")

def programs(key):
    if key in workshop.LEVEL:
        return workshop.programs(key)
    return ["def solve(x):\n    return "+expr+"\n" for expr in expressions(key)]

def identity(code):
    return sha256(code.encode("ascii")).hexdigest()

def select(scores,current):
    """Use only development pass counts. Prefer the current program on ties."""
    return max(range(len(scores)),key=lambda i:(scores[i],i==current,-i))
