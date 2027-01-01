import tempfile,unittest,sys,json,subprocess
from pathlib import Path
from install import install,installed,verify_source,project_default,uninstall,merge,dump
SOURCE=Path(__file__).resolve().parents[1]
class PublicInstall(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix="slash clean user ")
  self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name).resolve()
  self.global_dir=self.root/"profile"/".claude"
  self.projects=self.root/"projects"
  self.data=self.root/"private"
  self.projects.mkdir()
  self.project=self.projects/"Example"
  self.project.mkdir()
 def install(self):
  return install(self.global_dir,self.projects,self.data,SOURCE)
 def test_source_manifest_and_inventory(self):
  manifest=verify_source(SOURCE)
  self.assertNotIn("slash-runtime/lookup.json",manifest["hashes"])
  self.assertNotIn("slash-runtime/author_guest.py",manifest["hashes"])
  self.assertNotIn("slash-runtime/trial.json",manifest["hashes"])
 def test_fresh_install_hooks_menu_and_remove(self):
  self.assertEqual(self.install()["status"],"installed")
  base,cfg=installed(self.global_dir)
  self.assertEqual(Path(cfg["projects"]),self.projects)
  def hook(event,**kw):
   d=dict(agent_type="slash",hook_event_name=event,session_id="clean-user-test",cwd=str(self.project),**kw)
   r=subprocess.run([sys.executable,"-I","-B",str(base/"slash-runtime/dispatch.py")],input=json.dumps(d),capture_output=True,text=True,cwd=self.project,timeout=15,check=True)
   return json.loads(r.stdout)
  self.assertIn("ready",hook("SessionStart")["hookSpecificOutput"]["additionalContext"])
  for page in ("overview","capabilities","router","antpath","tokens","project","tools","lessons","academy","quality","maintenance","settings"):
   result=hook("UserPromptSubmit",prompt="/slash:menu "+page)
   self.assertIs(result["continue"],False, page)
   self.assertIn("SLASH",result["stopReason"],page)
  self.assertEqual(hook("PreToolUse",tool_name="Read",tool_input={"file_path":str(self.root/"unrelated.txt")})["hookSpecificOutput"]["permissionDecision"],"deny")
  self.assertEqual(project_default(self.global_dir,self.project,True)["status"],"enabled")
  with self.assertRaises(ValueError):uninstall(self.global_dir)
  self.assertEqual(project_default(self.global_dir,self.project,False)["status"],"disabled")
  hook("SessionEnd")
  self.assertEqual(uninstall(self.global_dir)["status"],"deactivated")
  self.assertTrue(base.exists())
  self.assertFalse((self.global_dir/"agents/slash.md").exists())
  self.assertEqual(json.loads((self.global_dir/"settings.json").read_text()),{})
 def test_preserves_unrelated_settings(self):
  self.global_dir.mkdir(parents=True)
  original={"theme":"dark","statusLine":{"command":"unrelated"},"model":"sonnet","hooks":{"SessionStart":[{"hooks":[{"command":"unrelated"}]}]}}
  p=self.global_dir/"settings.json";p.write_bytes(dump(original))
  self.install()
  new=json.loads(p.read_bytes());self.assertEqual(new["statusLine"],original["statusLine"])
  new["theme"]="light";p.write_bytes(dump(new))
  uninstall(self.global_dir)
  self.assertEqual(json.loads(p.read_bytes()),{**original,"theme":"light"})
 def test_existing_definition_refusal(self):
  p=self.global_dir/"agents/slash.md";p.parent.mkdir(parents=True);p.write_text("owner's existing agent")
  with self.assertRaises(ValueError):self.install()
  self.assertEqual(p.read_text(),"owner's existing agent")
  self.assertFalse((self.global_dir/"settings.json").exists())
 def test_existing_agent_default_refusal(self):
  self.install()
  f=self.project/".claude/settings.local.json";f.parent.mkdir();f.write_text('{"agent":"other","model":"sonnet"}')
  with self.assertRaises(ValueError):project_default(self.global_dir,self.project,True)
  self.assertEqual(json.loads(f.read_text())["agent"],"other")
 def test_changed_definition_detected(self):
  self.install()
  p=self.global_dir/"agents/slash.md";p.write_text("changed")
  with self.assertRaises(ValueError):installed(self.global_dir)
  with self.assertRaises(ValueError):uninstall(self.global_dir)
  self.assertEqual(p.read_text(),"changed")
 def test_changed_source_detected(self):
  import shutil
  local=self.root/"copy";local.mkdir()
  shutil.copytree(SOURCE/"package",local/"package")
  shutil.copyfile(SOURCE/"SOURCE-MANIFEST.json",local/"SOURCE-MANIFEST.json")
  (local/"package/agents/slash.md").write_text("changed")
  with self.assertRaises(ValueError):verify_source(local)
 def test_dedup_hook_conflict(self):
  a={"SessionStart":[{"hooks":[{"command":"x"}]}]}
  with self.assertRaises(ValueError):merge({"hooks":a},a)
 def test_no_project_parent_or_sibling(self):
  self.install()
  for p in (self.projects,self.root):
   with self.assertRaises(ValueError):project_default(self.global_dir,p,True)
 def test_source_portable(self):
  for p in (SOURCE/"package").rglob("*"):
   if p.is_file() and p.suffix in (".py",".md",".json",".txt"):
    s=p.read_text("utf8",errors="replace").lower()
    self.assertNotIn("c:/users/",s,p.name)
    self.assertNotRegex(s,r"claude_[a-z0-9]{12,}/claude-code")
 def test_registry_unique_and_license(self):
  rows=json.loads((SOURCE/"package/slash-runtime/registry.json").read_text("utf8"))
  self.assertEqual(len(rows),len({r["id"] for r in rows}))
  self.assertEqual(len(rows),832)
  self.assertTrue(all(r["license"] and r["source"].startswith("https://") for r in rows))
  self.assertTrue(all("claude_variant_at_build" not in r for r in rows))
