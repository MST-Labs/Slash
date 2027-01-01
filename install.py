"""Slash 3.0.1-preview: explicit Windows install, verify, enable/disable and uninstall.

No network, package manager, model request, login, billing or global default changes.
Close Claude Code sessions before install/uninstall. A fresh install never overwrites
another Slash or agent definition. Only an explicit individual project can be enabled.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import uuid

VERSION = "3.0.1-preview"
SOURCE = Path(__file__).resolve().parent
PROJECT_KEYS = ("id", "kind", "category", "description", "availability")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def dump(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

def safe(p):
    p = Path(os.path.abspath(p))
    if p.resolve() != p or p.is_symlink() or p.is_junction():
        raise ValueError("Linked paths are not supported: " + p.name)
    if p.is_file() and p.stat().st_nlink != 1:
        raise ValueError("Hard-linked file is not supported: " + p.name)
    return p

def read(p):
    return safe(p).read_bytes()

def optional(p):
    p = safe(p)
    if p.exists() and not p.is_file():
        raise ValueError("Expected ordinary file: " + p.name)
    return p.read_bytes() if p.exists() else None

def atomic(p, data, expected):
    p = safe(p)
    if optional(p) != expected:
        raise ValueError("File changed during operation: " + p.name)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = safe(p.with_name(p.name + ".slash-" + uuid.uuid4().hex + ".tmp"))
    try:
        with tmp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if optional(p) != expected:
            raise ValueError("File changed during operation: " + p.name)
        os.replace(tmp, p)
    finally:
        if tmp.is_file():
            tmp.unlink()

def inventory(root, omit=()):
    root = safe(root)
    result = {}
    for p in root.rglob("*"):
        safe(p)
        if p.is_dir():
            continue
        key = p.relative_to(root).as_posix()
        if key in omit:
            continue
        if not p.is_file():
            raise ValueError("Unexpected package entry")
        result[key] = digest(p.read_bytes())
    return result

def verify_source(source=SOURCE):
    source = safe(source)
    raw = json.loads(read(source / "SOURCE-MANIFEST.json"))
    if raw["version"] != VERSION or raw["hashes"] != inventory(source / "package"):
        raise ValueError("Source package differs from the release inventory")
    return raw

def path_string(path):
    value = safe(path).as_posix()
    if any(c in value for c in ('"', "'", "$", chr(96), "\n", "\r", ";", "&", "|", "<", ">", "%", "!")):
        raise ValueError("Unsupported shell metacharacter in installation path")
    return value

def build_stage(stage, global_dir, projects, data_dir, source=SOURCE):
    verify_source(source)
    stage, global_dir, projects, data_dir = map(safe, (stage, global_dir, projects, data_dir))
    if stage.exists() or not projects.is_dir():
        raise ValueError("Stage must be new and projects directory must exist")
    if projects == global_dir or projects.is_relative_to(global_dir) or global_dir.is_relative_to(projects) or projects == data_dir or projects.is_relative_to(data_dir) or data_dir.is_relative_to(projects):
        raise ValueError("Select a dedicated projects directory, separate from settings and data")
    python, package = path_string(Path(sys.executable)), path_string(global_dir / "slash-v3")
    shutil.copytree(source / "package", stage)
    for p in stage.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".json"):
            old = p.read_text("utf8")
            new = old.replace("@@PYTHON@@", python).replace("@@PACKAGE@@", package)
            if new != old:
                p.write_text(new, "utf8", newline="\n")
    rt = stage / "slash-runtime"
    rows = json.loads(read(rt / "registry.json"))
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate reference ID")
    (rt / "lookup.json").write_bytes(dump([{k: r[k] for k in PROJECT_KEYS} for r in rows]))
    (rt / "installation.json").write_bytes(dump(dict(global_dir=str(global_dir), projects=str(projects), data_dir=str(data_dir))))
    hashes = inventory(stage)
    (rt / "manifest.json").write_bytes(dump(dict(product="MST Services Slash", version=VERSION, status="active", hashes=hashes)))
    verify_package(stage)
    return hashes

def verify_package(stage):
    raw = json.loads(read(stage / "slash-runtime/manifest.json"))
    if raw.get("version") != VERSION or raw.get("status") != "active" or raw["hashes"] != inventory(stage, ("slash-runtime/manifest.json",)):
        raise ValueError("Installed package inventory differs")
    return raw["hashes"]

def read_settings(p):
    b = optional(p)
    obj = json.loads(b.decode("utf-8-sig")) if b is not None else {}
    if not isinstance(obj, dict):
        raise ValueError("Settings must be a JSON object")
    return b, obj

def merge(original, adds):
    obj = json.loads(json.dumps(original))
    hooks = obj.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("Malformed existing hooks")
    for event, groups in adds.items():
        current = hooks.setdefault(event, [])
        if not isinstance(current, list):
            raise ValueError("Malformed existing hook list")
        for group in groups:
            if group in current:
                raise ValueError("Slash hook already exists")
            current.append(group)
    return obj

def unmerge(current, adds, old):
    obj = json.loads(json.dumps(current))
    hooks = obj.get("hooks", {})
    for event, groups in adds.items():
        items = hooks.get(event, [])
        for group in groups:
            if items.count(group) != 1:
                raise ValueError("Slash hook modified or missing; do not overwrite")
            items.remove(group)
        if not items and event not in old.get("hooks", {}):
            hooks.pop(event, None)
    if not hooks and "hooks" not in old:
        obj.pop("hooks", None)
    return obj

def install(global_dir, projects, data_dir, source=SOURCE):
    global_dir, projects, data_dir = map(safe, (global_dir, projects, data_dir))
    target, receipt_dir = safe(global_dir/"slash-v3"), safe(data_dir/"install-receipt")
    settings = global_dir/"settings.json"
    if target.exists() or receipt_dir.exists():
        raise ValueError("Existing installation or receipt found. Keep it; use a different explicit installation only after review.")
    before, original = read_settings(settings)
    if "slash-runtime" in json.dumps(original.get("hooks", {})).lower():
        raise ValueError("Existing Slash hooks detected; not an upgrade installer")
    with tempfile.TemporaryDirectory(prefix="slash-build-") as td:
        stage = Path(td).resolve()/"package"
        hashes = build_stage(stage, global_dir, projects, data_dir, source)
        defs = {k:v for k,v in hashes.items() if k.startswith(("agents/","skills/","commands/"))}
        for k in defs:
            if safe(global_dir/k).exists():
                raise ValueError("Existing agent, command or skill: " + k)
        adds = json.loads(read(stage/"settings.json"))["hooks"]
        after = dump(merge(original, adds))
        global_dir.mkdir(parents=True, exist_ok=True)
        receipt_dir.mkdir(parents=True)
        atomic(receipt_dir/"settings-original.json", before if before is not None else b"{}", None)
        receipt = {"version": VERSION, "files": defs, "added_hooks":adds, "settings_was_absent":before is None}
        atomic(receipt_dir/"receipt.json", dump(receipt), None)
        done = []
        changed = False
        try:
            shutil.copytree(stage, target)
            verify_package(target)
            for k in defs:
                atomic(global_dir/k, read(target/k), None)
                done.append(k)
            atomic(settings, after, before)
            changed = True
            if json.loads(read(settings)) != json.loads(after):
                raise ValueError("Settings readback failed")
            for k,h in defs.items():
                if digest(read(global_dir/k)) != h:
                    raise ValueError("Definition readback failed")
            atomic(receipt_dir/"installed.json", dump({"status":"installed","version":VERSION}), None)
        except BaseException:
            if changed and optional(settings) == after:
                if before is None:
                    settings.unlink()
                else:
                    atomic(settings, before, after)
            for k in reversed(done):
                p = global_dir/k
                if optional(p) == read(target/k):
                    p.unlink()
            raise
    return {"status":"installed","definitions":len(defs),"hooks":sum(map(len,adds.values())),"projects":str(projects),"package":str(target)}

def installed(global_dir):
    base = safe(global_dir/"slash-v3")
    hashes = verify_package(base)
    cfg = json.loads(read(base/"slash-runtime/installation.json"))
    if safe(cfg["global_dir"]) != safe(global_dir):
        raise ValueError("Installation location mismatch")
    _,settings = read_settings(global_dir/"settings.json")
    required = json.loads(read(base/"settings.json"))["hooks"]
    if any(settings.get("hooks", {}).get(k,[]).count(group)!=1 for k,v in required.items() for group in v):
        raise ValueError("Hook missing or duplicated")
    for k,h in hashes.items():
        if k.startswith(("agents/","commands/","skills/")) and digest(read(global_dir/k))!=h:
            raise ValueError("Installed definition changed: "+k)
    return base,cfg

def project_default(global_dir, project, enable):
    _,cfg = installed(global_dir)
    project = safe(project)
    if not project.is_dir() or project.parent != safe(cfg["projects"]):
        raise ValueError("Select one immediate child of the configured projects folder")
    folder = safe(project/".claude")
    dest = safe(folder/"settings.local.json")
    old,local = read_settings(dest)
    _,shared = read_settings(folder/"settings.json")
    if enable:
        if shared.get("agent") not in (None,"slash") or local.get("agent") not in (None,"slash"):
            raise ValueError("Project already selects another agent")
        if (folder/"agents").exists() or any("slash-runtime" in json.dumps(c.get("hooks",{})).lower() for c in (local,shared)):
            raise ValueError("Project has local agents or Slash hooks; review manually")
        if local.get("agent")=="slash":return {"status":"already-enabled"}
        local["agent"]="slash"
    else:
        if local.get("agent")!="slash":return {"status":"not-enabled"}
        local.pop("agent")
    atomic(dest,dump(local),old)
    return {"status":"enabled" if enable else "disabled","project":str(project)}

def uninstall(global_dir):
    global_dir=safe(global_dir)
    base,cfg=installed(global_dir)
    receipt_dir=safe(Path(cfg["data_dir"])/"install-receipt")
    receipt=json.loads(read(receipt_dir/"receipt.json"))
    hashes=verify_package(base)
    defs={k:v for k,v in hashes.items() if k.startswith(("agents/","skills/","commands/"))}
    adds=json.loads(read(base/"settings.json"))["hooks"]
    if receipt["files"]!=defs or receipt["added_hooks"]!=adds:
        raise ValueError("Receipt does not match package")
    # Require explicit per-project disable rather than silently changing project defaults.
    for p in safe(cfg["projects"]).iterdir():
        if not p.is_dir() or p.is_symlink() or p.is_junction():continue
        for name in ("settings.local.json","settings.json"):
            _,obj=read_settings(p/".claude"/name)
            if obj.get("agent")=="slash":
                raise ValueError("Disable Slash in each project before uninstalling")
    old=json.loads(read(receipt_dir/"settings-original.json").decode("utf-8-sig"))
    config=global_dir/"settings.json"
    before,settings=read_settings(config)
    after=dump(unmerge(settings,adds,old))
    if (receipt_dir/"uninstalled.json").exists():
        raise ValueError("Deactivation receipt already exists")
    # Back up exact definitions in the verified retained package. On an error restore
    # only definitions we removed and exact settings we changed.
    done=[]
    atomic(config,after,before)
    try:
        for k,h in defs.items():
            p=safe(global_dir/k)
            if digest(read(p))!=h:
                raise ValueError("Definition changed during uninstall: "+k)
            p.unlink()
            done.append(k)
        atomic(receipt_dir/"uninstalled.json",dump({"status":"uninstalled","retained_package":str(base)}),None)
    except BaseException:
        for k in reversed(done):
            if optional(global_dir/k) is None:
                atomic(global_dir/k,read(base/k),None)
        if optional(config)==after:
            atomic(config,before,after)
        raise
    return {"status":"deactivated","retained_package":str(base),"private_data":"retained"}

def main():
    if os.name!="nt" or sys.version_info<(3,13):
        raise ValueError("Windows and Python 3.13 or newer required")
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        raise ValueError("Custom CLAUDE_CONFIG_DIR is not supported by this preview")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("install","verify","enable","disable","uninstall","check-source"))
    parser.add_argument("project",nargs="?",type=Path)
    parser.add_argument("--projects",type=Path)
    args=parser.parse_args()
    global_dir=Path.home()/".claude"
    data_dir=Path(os.environ["LOCALAPPDATA"])/"MST Services"/"Slash3"
    if args.action=="check-source":
        result={"status":"verified","files":len(verify_source()["hashes"])}
    elif args.action=="install":
        if args.projects is None:parser.error("--projects must name your projects directory")
        result=install(global_dir,args.projects,data_dir)
    elif args.action=="verify":
        _,cfg=installed(global_dir);result={"status":"verified","projects":cfg["projects"]}
    elif args.action in ("enable","disable"):
        if args.project is None:parser.error("Give the exact project folder")
        result=project_default(global_dir,args.project,args.action=="enable")
    else:
        result=uninstall(global_dir)
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as e:
        sys.exit("Slash: "+str(e))
