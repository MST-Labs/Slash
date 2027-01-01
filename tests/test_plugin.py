"""Offline tests of the exact built plugin and its subprocess entrypoint."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from build_plugin import make_plugin, zip_plugin

class Plugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix="slash-plugin-test-")
        cls.base=Path(cls.temp.name).resolve()
        cls.plugin=make_plugin(cls.base/"plugin")
        cls.script=cls.plugin/"slash-runtime/plugin_adapter.py"
        cls.archive=cls.base/"upload.zip"
        zip_plugin(cls.plugin,cls.archive)
    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()
    def setUp(self):
        self.temp2=tempfile.TemporaryDirectory(dir=self.base,prefix="profile-")
        self.addCleanup(self.temp2.cleanup)
        self.home=Path(self.temp2.name).resolve()
        self.user=self.home/"user";self.user.mkdir()
        self.local=self.home/"local";self.local.mkdir()
        self.projects=self.home/"projects";self.projects.mkdir()
        self.project=self.projects/"Project One";self.project.mkdir()
        self.other=self.projects/"Project Two";self.other.mkdir()
        self.storage=self.local/"MST Services"/"SlashPlugin"
        self.env=dict(os.environ,USERPROFILE=str(self.user),HOME=str(self.user),LOCALAPPDATA=str(self.local),CLAUDE_PLUGIN_OPTION_PROJECTS=str(self.projects))
        self.base_event={"agent_type":"slash-native:engineer","session_id":"plugin-test-session1","cwd":str(self.project)}
    def event(self,kind,**kwargs):
        data=dict(self.base_event,hook_event_name=kind,**kwargs)
        r=subprocess.run([sys.executable,"-I","-B",str(self.script)],input=json.dumps(data),encoding="utf8",capture_output=True,env=self.env,cwd=self.project,timeout=25)
        self.assertEqual(r.returncode,0,r.stderr)
        return json.loads(r.stdout)
    def start(self):
        r=self.event("SessionStart")
        self.assertIn("SLASH NATIVE READY",r["hookSpecificOutput"]["additionalContext"],r)
    def prompt(self,p):
        return self.event("UserPromptSubmit",prompt=p)
    def test_archive_root_manifest_and_integrity(self):
        with zipfile.ZipFile(self.archive) as z:
            self.assertIsNone(z.testzip())
            self.assertIn(".claude-plugin/plugin.json",z.namelist())
            self.assertEqual(len(set(z.namelist())),len(z.namelist()))
            m=json.loads(z.read(".claude-plugin/plugin.json"))
            self.assertEqual(m["name"],"slash-native")
            h=json.loads(z.read("slash-runtime/manifest.json"))["hashes"]
            self.assertEqual(set(h),set(z.namelist())-{"slash-runtime/manifest.json"})
            for name,digest in h.items():
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),digest)
            self.assertEqual(len(json.loads(z.read("hooks/hooks.json"))["hooks"]),11)
    def test_inert_for_normal_and_standalone(self):
        for kind,name in [("SessionStart","slash"),("PreToolUse","slash-critic"),("UserPromptSubmit","ordinary")]:
            self.assertEqual(self.event(kind,agent_type=name),{})
        self.assertFalse(self.storage.exists())
    def test_requires_project_configuration(self):
        del self.env["CLAUDE_PLUGIN_OPTION_PROJECTS"]
        self.assertIn("Configure",self.event("SessionStart")["hookSpecificOutput"]["additionalContext"])
        self.assertFalse(self.storage.exists())
    def test_existing_install_not_touched(self):
        old=self.user/".claude/slash-v3";old.mkdir(parents=True)
        f=old/"marker";f.write_text("unchanged",encoding="utf8")
        r=self.event("SessionStart")
        self.assertIn("Existing standalone Slash",r["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(f.read_text(),"unchanged")
        self.assertFalse(self.storage.exists())
    def test_legacy_hook_conflict(self):
        folder=self.user/".claude";folder.mkdir()
        settings=folder/"settings.json"
        settings.write_text(json.dumps({"hooks":{"SessionStart":[{"hooks":[{"command":"slash-runtime/dispatch.py"}]}]}}))
        before=settings.read_bytes()
        self.assertIn("Existing standalone Slash hooks",self.event("SessionStart")["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(before,settings.read_bytes())
        self.assertFalse(self.storage.exists())
    def test_scope_parent_not_project(self):
        self.assertIn("individual project",self.event("SessionStart",cwd=str(self.projects))["hookSpecificOutput"]["additionalContext"])
        self.assertFalse(self.storage.exists())
    def test_home_scope_rejected(self):
        self.env["CLAUDE_PLUGIN_OPTION_PROJECTS"]=str(self.user)
        self.assertIn("dedicated projects folder",self.event("SessionStart")["hookSpecificOutput"]["additionalContext"])
    def test_native_menus(self):
        self.start()
        for page in ("overview","capabilities","router","antpath","tokens","project","tools","lessons","academy","quality","maintenance","settings"):
            r=self.prompt("/slash-native:menu "+page)
            self.assertIs(r["continue"],False,r)
            self.assertIn(page.upper(),r["stopReason"])
        self.assertIn("Advisory only",self.prompt("/slash-native:router audit")["stopReason"])
        self.assertFalse((self.user/".claude/settings.json").exists())
    def test_no_session_bypass(self):
        r=self.event("PreToolUse",tool_name="Write",tool_input={"file_path":str(self.project/"x")})
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"],"deny")
    def test_cross_project_denied(self):
        self.start()
        r=self.event("PreToolUse",tool_name="Read",tool_input={"file_path":str(self.other/"x")})
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"],"deny")
        r=self.event("UserPromptSubmit",cwd=str(self.other),prompt="/slash-native:menu")
        self.assertIn("binding",r["reason"].lower())
    def test_no_unbound_or_writable_critic(self):
        r=self.event("PreToolUse",agent_type="slash-native:critic",agent_id="critic-fixture",tool_name="Read",tool_input={"file_path":str(self.project/"x")})
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"],"deny")
        self.start()
        r=self.event("PreToolUse",agent_type="slash-native:critic",agent_id="critic-fixture",tool_name="Write",tool_input={"file_path":str(self.project/"x")})
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"],"deny")
    def test_scoped_reviewer_only(self):
        self.start()
        prompt="Assignment: note-plugin-1\nRequirements: review\nDeliverable: result\nEvidence: local tests"
        for name in ("slash-critic","other:critic"):
            r=self.event("PreToolUse",tool_name="Agent",tool_use_id="fake-123",tool_input={"subagent_type":name,"prompt":prompt})
            self.assertEqual(r["hookSpecificOutput"]["permissionDecision"],"deny")
        r=self.event("PreToolUse",tool_name="Agent",tool_use_id="real-123",tool_input={"subagent_type":"slash-native:critic","prompt":prompt})
        self.assertEqual(r,{})
        r=self.event("PreToolUse",tool_name="Agent",tool_use_id="again-123",tool_input={"subagent_type":"slash-native:critic","prompt":prompt})
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"],"deny")
    def test_no_unapproved_academy(self):
        self.start()
        r=self.prompt("/slash-native:academy train one")
        self.assertEqual(r["decision"],"block")
    def test_no_owner_flag(self):
        self.start()
        command='"'+Path(sys.executable).as_posix()+'" -I -B "'+(self.plugin/"slash-runtime/slash.py").as_posix()+'" state clear --approved'
        r=self.event("PreToolUse",tool_name="Bash",tool_input={"command":command})
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"],"deny")
    def test_config_immutable(self):
        self.start()
        before=(self.storage/"installation.json").read_bytes()
        alternative=self.home/"more-projects";alternative.mkdir()
        self.env["CLAUDE_PLUGIN_OPTION_PROJECTS"]=str(alternative)
        r=self.event("SessionStart")
        self.assertIn("configuration differs",r["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(before,(self.storage/"installation.json").read_bytes())
    def companion(self,*args):
        r=subprocess.run([sys.executable,"-I","-B",str(self.plugin/"slash-runtime/slash.py"),*args],encoding="utf8",capture_output=True,env=self.env,cwd=self.project,timeout=25)
        self.assertEqual(r.returncode,0,r.stderr)
        return json.loads(r.stdout)
    def test_scoped_async_receipt_and_completed_ledger(self):
        # Synthetic host events, not a real Claude review.
        self.start()
        self.companion("task","plugin fixture repair","unit")
        tid=self.companion("state","export")["task"]["id"]
        self.companion("check","1","pass","unit","initial")
        self.companion("flow","draft","draft")
        self.companion("check","1","pass","unit","improved")
        self.companion("flow","improve","change","unit")
        prompt=f"Assignment: {tid}\nRequirements: unit\nDeliverable: fixture code\nEvidence: unit"
        d={"tool_use_id":"plugin-async-12","tool_name":"Agent","tool_input":{"subagent_type":"slash-native:critic","prompt":prompt}}
        self.assertEqual(self.event("PreToolUse",**d),{})
        self.event("SubagentStart",agent_type="slash-native:critic",agent_id="async-critic-1")
        self.event("PostToolUse",**d,tool_response={"status":"async_launched","agentId":"async-critic-1"})
        result={"tool_name":"SubagentHandback","tool_input":{"message":f"Reviewed: {tid}\nEvidence: unit\nFindings: synthetic only"}}
        self.event("PostToolUse",agent_type="slash-native:critic",agent_id="wrong-agent",**result)
        self.assertNotIn("returned",self.companion("state","export")["task"]["quality"])
        self.event("PostToolUse",agent_type="slash-native:critic",agent_id="async-critic-1",**result)
        self.assertIn("returned",self.companion("state","export")["task"]["quality"])
        self.companion("flow","review","async-critic-1","fixture evidence")
        self.companion("check","1","pass","unit","after async fixture")
        self.companion("flow","finish","fixture disposition","verified")
        q=self.companion("state","export")["task"]["quality"]
        self.assertEqual(q["reviewer"],"slash-native:critic")
        self.assertEqual(q["stage"],"finished")
        self.assertIn("Verified",self.prompt("/slash-native:menu project")["stopReason"])
    def test_alias_academy_gate(self):
        self.start()
        self.assertEqual(self.prompt("/slash-native:slash-academy train one")["decision"],"block")
    def test_tamper_detected_before_storage(self):
        t=self.plugin/"README.md"
        original=t.read_bytes()
        try:
            t.write_bytes(original+b"\nchanged")
            r=self.event("SessionStart")
            self.assertIn("integrity failed",r["hookSpecificOutput"]["additionalContext"])
            self.assertFalse(self.storage.exists())
        finally:t.write_bytes(original)

if __name__=="__main__": unittest.main()
