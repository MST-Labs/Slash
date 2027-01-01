"""Offline lexical index. Never evaluate reference data or use queries as paths."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from math import log
from pathlib import Path
import re

_STOP = set("a an and are as at be by can do for from how i in is it my of on or please the this to use using when with you your".split())
_NORMAL = {"c++":"cpp", "c#":"csharp", ".net":"dotnet", "py":"python", "ts":"typescript",
           "js":"javascript", "golang":"go", "postgresql":"postgres", "postgresqls":"postgres",
           "reviewer":"review", "reviewing":"review", "testing":"test", "tests":"test",
           "fixing":"fix", "resolver":"fix", "repair":"fix", "errors":"error", "bugs":"bug",
           "planning":"plan", "planner":"plan", "db":"database", "migrations":"migration",
           "a11y":"accessibility", "optimizing":"performance", "optimize":"performance",
           "architecture":"architect", "designing":"design", "ml":"mle"}
_ALIAS = {"pytest":"python test", "wcag":"accessibility", "xunit":"csharp test", "stacktrace":"bug",
          "tsx":"react typescript", "slow":"performance", "latency":"performance",
          "schema":"database", "indexes":"database", "sql":"database", "cargo":"rust",
          "pip":"python", "gradle":"build", "keyboard":"accessibility", "oauth":"security",
          "bug":"fix", "audit":"review", "compiler":"build", "compilation":"build",
          "javascript":"typescript", "migrate":"migration", "deployment":"deploy"}
_FOCUS = set("python javascript typescript kotlin csharp cpp php swift rust go ruby django springboot react "
             "vue laravel dart flutter java security postgres memory docker pytorch".split())


def tokens(text):
    words = re.findall(r"c\+\+|c#|\.net|[a-z0-9]+", text.casefold())
    return {_NORMAL.get(w,w) for w in words if w not in _STOP}


@lru_cache(maxsize=1)
def _registry():
    rows = json.loads(Path(__file__).with_name("registry.json").read_text(encoding="utf-8"))
    by_id = {r["id"]:r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate registry ids")
    return by_id


def all_records():
    return _registry().values()


def get(id):
    return _registry()[id]

@lru_cache(maxsize=1)
def summaries():
    rows=json.loads(Path(__file__).with_name("lookup.json").read_text(encoding="utf8"))
    return {r["id"]:r for r in rows}


@lru_cache(maxsize=1)
def _index():
    index = defaultdict(dict)
    for r in summaries().values():
        key = r["id"]
        name = tokens(key.partition(":")[2])
        for token in tokens(r["description"]) | tokens(r["category"]) | name:
            index[token][key] = 4 if token in name else 1
    return index


def search(query, limit=5):
    """ID/description matching with corpus rarity and specialist weighting."""
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be 1..100")
    query = query[:4096].strip().casefold()
    weights = {w:1.0 for w in sorted(tokens(query))}
    website=bool({"website","webpage","homepage"} & weights.keys() or
                 re.search(r"\b(?:landing page|web site|web app)\b",query))
    if website and not {"error","failure","failed","compiler","compilation"}.intersection(weights):
        weights.pop("build",None)
        weights.update(frontend=1.6,design=0.8)
    if "playwright" in weights:
        weights.update(e2e=1.8,playwright=1.5)
    for word in list(weights):
        for related in _ALIAS.get(word,"").split():
            weights.setdefault(related,0.65)
    scores = Counter()
    matched = Counter()
    index = _index()
    catalog=summaries()
    total = len(catalog)
    for word, weight in weights.items():
        matches = index.get(word, {})
        rarity = log(1 + total/(1+len(matches)))
        for key, boost in matches.items():
            scores[key] += weight*rarity*boost
            matched[key] += weight
    for key in scores:
        r = catalog[key]
        kind = r["kind"]
        bias = {"agent":1.12, "skill":1.07, "command":0.92, "connector":0.83}.get(kind, 0.6)
        name = tokens(key.partition(":")[2])
        if "playwright" in weights and "e2e" not in name and "playwright" not in name:
            bias *= 0.2
        if website and "frontend" in weights and "frontend" in name:
            bias *= 2.0
        focus = _FOCUS.intersection(weights)
        if focus and not focus.intersection(name):
            bias *= 0.68 if any(key in index.get(w,{}) for w in focus) else 0.32
        if name == set(weights):
            bias *= 2.0
        if "review" in weights and key == "agent:code-reviewer":
            bias *= 1.15
        if r["availability"].startswith("Restricted"):
            bias = 0.05
        scores[key] *= bias*(1+0.38*matched[key])
        if key.casefold() == query or key.partition(":")[2].casefold() == query:
            scores[key] += 1e4
    return [{field:catalog[key][field] for field in ("id","description","category","availability")}
            for key in sorted(scores, key=lambda k:(-scores[k],k))[:limit]]
