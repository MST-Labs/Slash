"""Temporary clean simulated Windows home. No real Claude settings or API access."""
import atexit,tempfile,sys
from pathlib import Path
from install import install
TEMP=tempfile.TemporaryDirectory(prefix="slash-regression-")
atexit.register(TEMP.cleanup)
HOME=Path(TEMP.name).resolve()
PARENT=HOME/"projects"
PARENT.mkdir()
ROOT=PARENT/"Test Project A";ROOT.mkdir()
OTHER=PARENT/"Test Project B";OTHER.mkdir()
old=PARENT/"Slash Native Pilot"/".claude/agents";old.mkdir(parents=True)
(old/"slash.md").write_text("---\nname: slash\n---\nfixture","utf8")
GLOBAL=HOME/"profile"/".claude"
install(GLOBAL,PARENT,HOME/"data")
BASE=GLOBAL/"slash-v3"
sys.path.insert(0,str(BASE/"slash-runtime"))
