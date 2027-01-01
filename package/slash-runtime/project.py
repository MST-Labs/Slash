"""Static, bounded project intelligence. No project imports, commands or persisted source."""
import ast, hashlib, json, os, re, posixpath
from pathlib import Path
from collections import defaultdict

ANALYZER=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
SKIP={".git",".hg",".svn",".venv","venv","node_modules","__pycache__",".claude",".codex","dist","build","target","vendor","coverage","out",".next","bin","obj","licenses"}
EXT=set("py js ts jsx tsx mjs cjs php cs go rs java kt rb sql vue swift dart cpp h c html css md toml json yaml yml".split())
def linked(p):
    return p.is_symlink() or p.is_junction() or bool(getattr(p.lstat(),"st_file_attributes",0)&1024)

def dependency_graph(files,known):
    """Resolve local imports against names already in scope, never by opening requested paths."""
    reverse=defaultdict(set)
    aliases=defaultdict(set)
    for path in known:
        stem=posixpath.splitext(path)[0]
        aliases[stem].add(path)
        if stem.endswith(("/index","/__init__")):
            aliases[posixpath.dirname(stem)].add(path)
    for path,info in files.items():
        parent=posixpath.dirname(path)
        links=set()
        for module in info.get("imports",()):
            if path.endswith(".py"):
                dots=len(module)-len(module.lstrip("."))
                target=module[dots:].replace(".","/")
                if dots:
                    target=posixpath.normpath(posixpath.join(parent,"../"*(dots-1),target))
                elif target not in aliases:
                    target=posixpath.join(parent,target)
            elif module.startswith(("./","../")):
                target=posixpath.normpath(posixpath.join(parent,module))
            else:
                continue
            matches={target} if target in known else aliases.get(target,set())
            if len(matches)==1:
                links.update(matches)
            elif matches:
                info.setdefault("ambiguous",[]).append(module)
        info["dependencies"]=sorted(links-{path})
        for src in info["dependencies"]:
            reverse[src].add(path)
    return reverse

def inspect(root,previous=None,focus="",budget=2000,cache=None,original_edges=None):
    files={}
    duplicates=defaultdict(list)
    skipped=0
    size=0
    owners=[]
    observed=set()
    errors=[]
    for parent,dirs,names in os.walk(root,onerror=lambda e:errors.append(e.errno)):
        d=Path(parent)
        dirs[:]=sorted(n for n in dirs if n.lower() not in SKIP and not n.startswith(".") and not linked(d/n)
                       and not any((d/n/vcs).exists() for vcs in (".git",".hg",".svn")))
        if d==root and ".github" not in dirs and (d/".github").is_dir() and not linked(d/".github"):
            owner=d/".github/CODEOWNERS"
            if owner.is_file() and not linked(owner) and not (d/".github/.git").exists():
                owners.append(".github/CODEOWNERS")
        for name in sorted(names):
            p=d/name
            rel=p.relative_to(root).as_posix()
            if name=="CODEOWNERS" and not linked(p):
                owners.append(rel)
            if name.startswith(".") or p.suffix[1:] not in EXT or re.search(r"secret|credentials|token[._]|password|registry\.json|lock\.json|\.min\.",name,re.I):
                continue
            observed.add(rel)
            if len(files)>=budget or size>=24000000:
                skipped+=1
                continue
            try:
                if linked(p) or not p.is_file() or p.stat().st_nlink>1 or p.stat().st_size>400000:
                    skipped+=1
                    continue
                raw=p.read_bytes()
                size+=len(raw)
                s=raw.decode("utf8")
            except (OSError, UnicodeError):
                skipped+=1
                continue
            sha=hashlib.sha256(raw).hexdigest()
            if len(raw)>100:
                duplicates[sha].append(rel)
            prior=(cache or {}).get(rel)
            if prior and prior.get("hash")==sha:
                files[rel]={k:v for k,v in prior.items() if k not in ("ambiguous","dependencies","used_by")}
                continue
            info=files[rel]={"hash":sha,"test":bool(re.search(r"(^|[/._-])(test[s]?|spec)([/._-]|$)",rel,re.I))}
            if p.suffix==".py":
                try:
                    tree=ast.parse(s)
                    info["interfaces"]=[n.name for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))][:60]
                    imports=[]
                    for n in ast.walk(tree):
                        if isinstance(n,ast.Import):
                            imports.extend(a.name for a in n.names)
                        elif isinstance(n,ast.ImportFrom):
                            prefix="."*n.level
                            if n.module:
                                imports.append(prefix+n.module)
                                imports.extend(prefix+n.module+"."+a.name for a in n.names if a.name!="*")
                            else:
                                imports.extend(prefix+a.name for a in n.names)
                    info["imports"]=imports
                except (SyntaxError,ValueError,RecursionError):
                    info["parse"]="failed"
            elif p.suffix==".sql":
                info["tables"]=re.findall(r"(?i)CREATE\s+TABLE\s+(?:IF NOT EXISTS\s+)?(\w+)",s)
                info["references"]=re.findall(r"(?i)REFERENCES\s+(\w+)",s)
            elif name=="package.json":
                try:
                    data=json.loads(s)
                    if not all(isinstance(data.get(k,{}),dict) for k in ("dependencies","devDependencies")):
                        raise ValueError("Invalid dependencies")
                    info["imports"]=list(data.get("dependencies",{}))+list(data.get("devDependencies",{}))
                except (ValueError,TypeError,AttributeError,RecursionError):
                    info["parse"]="failed"
            else:
                info["imports"]=re.findall(r"""(?:from\s+|require\(|import\s+)['"]([./\w@-]+)""",s)[:80]
                info["interfaces"]=re.findall(r"(?:export\s+(?:default\s+)?(?:class|const|function|interface|type)|public\s+class|func|fn)\s+(\w+)",s)[:60]
            info["todos"]=len(re.findall(r"\b(?:TODO|FIXME)\b",s))
    current={k:v["hash"] for k,v in files.items()}
    old=previous or {}
    missing=old.keys()-observed
    unknown=(observed-current.keys()) | (missing if errors else set())
    changed={k for k,v in current.items() if old.get(k)!=v} | (missing-unknown)
    for key in unknown & old.keys():
        current[key]=old[key]
    known=observed|old.keys()
    reverse=dependency_graph(files,known)
    targets=set(focus) if isinstance(focus,list) else {focus} if focus else set()
    if targets-known:
        raise ValueError("Focus must be an indexed project-relative file")
    affected=targets.copy() if targets else changed.copy() if previous is not None else set()
    for path,info in files.items():
        info["used_by"]=sorted(reverse.get(path,()))
    if original_edges is not None:
        affected.update(changed)
        for caller,dependencies in original_edges.items():
            for dependency in dependencies:
                reverse[dependency].add(caller)
    pending=list(affected)
    while pending:
        for dst in reverse.get(pending.pop(),()):
            if dst not in affected:
                pending.append(dst)
                affected.add(dst)
    return dict(files=files,owners=owners,skipped=skipped,changed=sorted(changed) if previous is not None else [],
                missing_from_scan=sorted(missing-unknown),scan_errors=len(errors),unverified_count=len(unknown),
                affected_tests=sorted(k for k in affected if files.get(k,{}).get("test")),
                affected=sorted(affected),duplicate_groups=[v for v in duplicates.values() if len(v)>1],
                baseline=current,warning="Static hints only. Verify ownership, dynamic edges, unused code and behavior manually.")
