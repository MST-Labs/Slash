import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fixture import ROOT,BASE,OTHER
import native,initial_work,slash,author,scope3
class Native(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.home=Path(self.tmp.name).resolve()
  self.base=dict(agent_type="slash",session_id="native-fixture-A",cwd=str(ROOT),hook_event_name="UserPromptSubmit")
  self.prev=Path.cwd();os.chdir(ROOT);self.addCleanup(os.chdir,self.prev)
  native.handle(dict(self.base,hook_event_name="SessionStart"),self.home)
 def h(self,p,**args):return native.handle(dict(self.base,prompt=p,**args),self.home,guard=lambda:None)
 def test_manifest(self):initial_work.verify_runtime(BASE)
 def test_plain_claude_untouched(self):
  untouched=self.home/"normal";self.assertEqual(native.handle(dict(self.base,agent_type="",prompt="/slash:menu"),untouched),{})
  self.assertFalse(untouched.exists())
 def test_main_menu(self):
  for command in ["/slash","/slash:status","/slash:menu"]+["/slash:menu "+p for p in native.PAGES]:
   out=self.h(command);self.assertIs(out["continue"],False);self.assertIn("SLASH",out["stopReason"])
 def test_display_not_policy_block(self):
  for command in ("/slash:menu","/slash:status","/slash:router","/slash:academy","/slash:maintenance"):
   reply=self.h(command);self.assertIs(reply["continue"],False);self.assertNotIn("decision",reply);self.assertTrue(reply["stopReason"])
  self.assertEqual(self.h("/slash:academy train one")["decision"],"block")
 def test_overview_lists_all_pages(self):
  reply=self.h("/slash:menu")["stopReason"]
  for page in native.PAGES:self.assertIn(page,reply)
 def test_menu_typo_aliases(self):
  for command in ("/slash:menu.","slash:menu.","/SLASH:MENU","/slash:menu lessons.","slash:MENU settings!", "  /slash:status?  "):
   reply=self.h(command);self.assertIs(reply["continue"],False);self.assertIn("SLASH",reply["stopReason"])
 def test_do_not_normalize_actions_or_prose(self):
  for command in ("slash:academy authorize included-only.","/slash:academy train one.","please open slash:menu","slash:maintenance now","slash:menu;run something","slash:menu\nrun something"):
   self.assertEqual(native.normalize_display_command(command),command)
 def test_budget_invalid_input_local(self):
  for cmd in ("/slash:budget 50","/slash:budget set 10000"):
   self.assertEqual(self.h(cmd)["decision"],"block")
  self.assertIs(self.h("/slash:budget.")["continue"],False)
 def test_legacy_academy_training_gated(self):
  self.assertEqual(self.h("/slash-academy train one")["decision"],"block")
 def test_router(self):
  self.assertEqual(native.recommend("typo security migration")["model"],"opus")
  self.assertEqual(native.recommend("format documentation")["model"],"sonnet")
  self.assertEqual(native.recommend("unknown task")["model"],"host")
  r=self.h("/slash:router complex architecture");self.assertIn("Last model reported by host: Not measured",r["stopReason"]);self.assertIn("Advisory only",r["stopReason"])
 def test_model_observed(self):
  native.handle(dict(self.base,hook_event_name="SessionStart",model="claude-opus-5-6",source="startup"),self.home)
  self.assertIn("claude-opus-5-6",self.h("/slash:router documentation")["stopReason"])
  native.handle(dict(self.base,hook_event_name="PostModelSwitch",to_model="claude-sonnet-5-6"),self.home)
  self.assertIn("claude-sonnet-5-6",self.h("/slash:router")["stopReason"])
 def test_ordinary_prompt(self):
  secret="Test-unique-do-not-store-opaque-marker-123"
  x=self.h("audit "+secret);self.assertIn("Slash Router advisory: opus/high",x["hookSpecificOutput"]["additionalContext"])
  for p in self.home.rglob("*"):
   if p.is_file():self.assertNotIn(secret,p.read_text("utf8"))
 def test_authorize(self):
  self.assertIn("blocked",self.h("/slash:academy train one")["reason"])
  self.assertIn("authorization recorded",self.h(native.AUTH)["reason"])
  token=native.session_id(self.base)
  self.assertIn(token,self.h("/slash:academy train one")["hookSpecificOutput"]["additionalContext"])
  self.assertEqual(native.auth_folder(self.home,token,ROOT).name,token)
 def test_expiry_and_scope(self):
  token=native.authorize(dict(self.base,prompt=native.AUTH),self.home,ROOT,lambda:None,clock=lambda:100)
  with self.assertRaises(ValueError):native.auth_folder(self.home,token,ROOT,clock=lambda:100+7201)
  with self.assertRaises(ValueError):native.auth_folder(self.home,token,ROOT.parent,clock=lambda:101)
  with self.assertRaises(ValueError):native.auth_folder(self.home,"a"*64,ROOT,clock=lambda:101)
 def test_auth_failure(self):
  def deny():raise ValueError("billing not verified")
  with self.assertRaises(ValueError):native.handle(dict(self.base,prompt=native.AUTH),self.home,guard=deny)
  self.assertFalse((self.home/"sessions").exists())
 def test_model_switch_revokes(self):
  self.h(native.AUTH)
  native.handle(dict(self.base,hook_event_name="PostModelSwitch",to_model="different"),self.home)
  self.assertIn("blocked",self.h("/slash:academy train one")["reason"])
 def test_training_pause_resume_stop(self):
  token=native.authorize(dict(self.base,prompt=native.AUTH),self.home,ROOT,lambda:None)
  author.store(self.home,lambda s:author.begin(s,"one",7200,token),True)
  with patch.object(native,"storage",return_value=self.home),patch.object(author,"step",return_value={}):
   native.academy_cli(token,["session","pause"],self.home)
   self.assertEqual(author.run(["progress"],self.home)["job"]["status"],"paused")
   native.academy_cli(token,["session","resume"],self.home)
   self.assertEqual(author.run(["progress"],self.home)["job"]["status"],"running")
   native.academy_cli(token,["session","stop"],self.home)
   self.assertEqual(author.run(["progress"],self.home)["job"]["status"],"stopped")
 def test_maintenance(self):
  self.assertIn("integrity: verified",self.h("/slash:maintenance")["stopReason"])
 def test_review_once_and_memory(self):
  # Synthetic event fixture only, not a real Claude review.
  def cmd(*a):return slash.execute(list(a),ROOT,self.home)
  cmd("task","portable calculation repair","unit tests")
  state=cmd("state","export");tid=state["task"]["id"]
  cmd("check","1","pass","unit","initial fixture passes");cmd("flow","draft","initial fixture")
  cmd("check","1","pass","unit","improvement fixture passes");cmd("flow","improve","improved","unit")
  d=dict(self.base,tool_use_id="fake-native-review",tool_name="Agent",tool_input={"subagent_type":"slash-critic","prompt":f"Assignment: {tid}\nRequirements: unit\nDeliverable: fixture code\nEvidence: unit"})
  self.assertEqual(native.handle(dict(d,hook_event_name="PreToolUse"),self.home),{})
  self.assertEqual(native.handle(dict(d,hook_event_name="PreToolUse"),self.home)["hookSpecificOutput"]["permissionDecision"],"deny")
  result={"agentId":"fixture-critic","status":"completed","content":[{"type":"text","text":f"Reviewed: {tid}\nEvidence: unit fixture\nFindings: synthetic only"}]}
  native.handle(dict(d,hook_event_name="PostToolUse",tool_response=result),self.home)
  cmd("flow","review","fixture-critic","fixture evidence")
  cmd("check","1","pass","unit","after review fixture");cmd("flow","finish","fixture disposition","verified")
  self.assertTrue(initial_work.eligible(cmd("state","export")["task"]))
  # New native session can read evidence from the same project storage.
  native.handle(dict(self.base,session_id="native-fixture-B",hook_event_name="SessionStart"),self.home)
  v=native.handle(dict(self.base,session_id="native-fixture-B",prompt="/slash:menu project"),self.home)
  self.assertIn("Verified",v["stopReason"])
  self.assertEqual(native.handle(dict(self.base,session_id="native-fixture-B",hook_event_name="Stop"),self.home),{})
 def test_async_receipt(self):
  def cmd(*a):return slash.execute(list(a),ROOT,self.home)
  cmd("task","native async fixture repair","unit")
  tid=cmd("state","export")["task"]["id"]
  cmd("check","1","pass","unit","initial");cmd("flow","draft","draft")
  cmd("check","1","pass","unit","improved");cmd("flow","improve","change","unit")
  d=dict(self.base,tool_use_id="fake-native-async",tool_name="Agent",tool_input={"subagent_type":"slash-critic","prompt":f"Assignment: {tid}\nRequirements: unit\nDeliverable: fixture code\nEvidence: unit"})
  self.assertEqual(native.handle(dict(d,hook_event_name="PreToolUse"),self.home),{})
  native.handle(dict(self.base,agent_type="slash-critic",agent_id="async-critic-1",hook_event_name="SubagentStart"),self.home)
  native.handle(dict(d,hook_event_name="PostToolUse",tool_response={"status":"async_launched","agentId":"async-critic-1","isAsync":True}),self.home)
  self.assertNotIn("returned",cmd("state","export")["task"]["quality"])
  result={"hook_event_name":"PostToolUse","tool_name":"SubagentHandback","tool_input":{"message":f"Reviewed: {tid}\nEvidence: unit\nFindings: synthetic only"}}
  native.handle(dict(self.base,agent_type="slash-critic",agent_id="wrong-agent",**result),self.home)
  self.assertNotIn("returned",cmd("state","export")["task"]["quality"])
  native.handle(dict(self.base,agent_type="slash-critic",agent_id="async-critic-1",**result),self.home)
  native.handle(dict(self.base,agent_type="slash-critic",agent_id="async-critic-1",**result),self.home)
  self.assertIn("returned",cmd("state","export")["task"]["quality"])
  cmd("flow","review","async-critic-1","fixture evidence")
  cmd("check","1","pass","unit","after async fixture");cmd("flow","finish","fixture disposition","verified")
  self.assertTrue(initial_work.eligible(cmd("state","export")["task"]))
 def test_stop_never_loops(self):
  self.assertEqual(native.handle(dict(self.base,cwd=str(ROOT.parent),hook_event_name="Stop"),self.home),{})
  self.assertEqual(native.handle(dict(self.base,hook_event_name="Stop",stop_hook_active=True),self.home),{})
  d=native.handle(dict(self.base,cwd=str(ROOT.parent),prompt="run test"),self.home)
  self.assertEqual(d["decision"],"block")
 def test_protected_grant(self):
  d=native.handle(dict(self.base,hook_event_name="PreToolUse",tool_name="Write",tool_input={"file_path":str(BASE/"settings.json")}),self.home)
  self.assertEqual(d["hookSpecificOutput"]["permissionDecision"],"deny")
  d=native.handle(dict(self.base,hook_event_name="PreToolUse",tool_name="Bash",tool_input={"command":'python "x/native.py" hook'}),self.home)
  self.assertEqual(d["hookSpecificOutput"]["permissionDecision"],"deny")
  token=native.authorize(dict(self.base,prompt=native.AUTH),self.home,ROOT,lambda:None)
  with self.assertRaises(ValueError):native.academy_cli(token,["offline","train","all"],self.home)
 def test_expired_control_stop(self):
  token=native.authorize(dict(self.base,prompt=native.AUTH),self.home,ROOT,lambda:None)
  author.store(self.home,lambda s:author.begin(s,"one",7200,token),True)
  native.revoke(self.base,self.home)
  res=native.academy_cli(token,["session","pause"],self.home)
  self.assertEqual(res["job"]["status"],"paused")
  with self.assertRaises(ValueError):native.academy_cli(token,["session","resume"],self.home)
  self.assertEqual(native.academy_cli(token,["session","stop"],self.home)["job"]["status"],"stopped")
 def test_shell_guard(self):
  for tool in ("Bash","PowerShell"):
   for command in ('python "x/native.py" "hook" < e.json','native.py hook<e.json','echo fake > .claude/native-data/grant'):
    d=native.handle(dict(self.base,hook_event_name="PreToolUse",tool_name=tool,tool_input={"command":command}),self.home)
    self.assertEqual(d["hookSpecificOutput"]["permissionDecision"],"deny")
  cmd=f'"{sys.executable.replace(chr(92),"/")}" -I -B "{(BASE/"slash-runtime/slash.py").as_posix()}" help'
  self.assertEqual(native.handle(dict(self.base,hook_event_name="PreToolUse",tool_name="Bash",tool_input={"command":cmd}),self.home),{})
 def test_early_handback(self):
  def cmd(*a):return slash.execute(list(a),ROOT,self.home)
  cmd("task","native early result fixture","unit")
  tid=cmd("state","export")["task"]["id"]
  cmd("check","1","pass","unit","initial");cmd("flow","draft","draft")
  cmd("check","1","pass","unit","improved");cmd("flow","improve","change","unit")
  d=dict(self.base,tool_use_id="fake-native-early",tool_name="Agent",tool_input={"subagent_type":"slash-critic","prompt":f"Assignment: {tid}\nRequirements: unit\nDeliverable: fixture code\nEvidence: unit"})
  self.assertEqual(native.handle(dict(d,hook_event_name="PreToolUse"),self.home),{})
  native.handle(dict(self.base,agent_type="slash-critic",agent_id="early-critic",hook_event_name="SubagentStart"),self.home)
  native.handle(dict(self.base,agent_type="slash-critic",agent_id="early-critic",hook_event_name="SubagentStop",last_assistant_message=f"Reviewed: {tid}\nEvidence: unit\nFindings: synthetic only"),self.home)
  self.assertNotIn("returned",cmd("state","export")["task"]["quality"])
  native.handle(dict(d,tool_use_id="wrong-tool",hook_event_name="PostToolUse",tool_response={"status":"async_launched","agentId":"early-critic"}),self.home)
  self.assertNotIn("returned",cmd("state","export")["task"]["quality"])
  native.handle(dict(d,hook_event_name="PostToolUse",tool_response={"status":"async_launched","agentId":"early-critic"}),self.home)
  self.assertIn("returned",cmd("state","export")["task"]["quality"])
 def test_project_binding(self):
  self.assertEqual(scope3.load_binding(self.home,self.base),ROOT)
  other=dict(self.base,session_id="different-session",cwd=str(OTHER),hook_event_name="SessionStart")
  native.handle(other,self.home)
  self.assertEqual(scope3.load_binding(self.home,other),OTHER)
  self.assertIn("scope",native.handle(dict(self.base,cwd=str(OTHER),hook_event_name="PreToolUse",tool_name="Bash"),self.home)["hookSpecificOutput"]["permissionDecisionReason"])
  with self.assertRaises(ValueError):native.handle(dict(other,session_id=self.base["session_id"]),self.home)
 def test_legacy_pilot_inert(self):
  old=ROOT.parent/"Slash Native Pilot"
  d=dict(self.base,session_id="old-pilot",cwd=str(old),prompt="/slash:menu")
  self.assertEqual(native.handle(d,self.home),{})
  self.assertIsNone(scope3.load_binding(self.home,d))
 def test_unbound_main_denied(self):
  d=dict(self.base,session_id="unbound-session",prompt="/slash:menu")
  self.assertEqual(native.handle(d,self.home)["decision"],"block")
 def test_project_data_isolation(self):
  slash.execute(["task","A task","check"],ROOT,self.home)
  self.assertEqual(slash.execute(["state","export"],OTHER,self.home),{})
 def test_mid_session_override_does_not_disable_gate(self):
  with patch.object(scope3,"local_override",return_value=True):
   d=dict(self.base,hook_event_name="PreToolUse",tool_name="Write",tool_input={"file_path":str(OTHER/"sample.txt")})
   self.assertEqual(native.handle(d,self.home)["hookSpecificOutput"]["permissionDecision"],"deny")
 def test_cross_project_read_denied(self):
  d=dict(self.base,hook_event_name="PreToolUse",tool_name="Read",tool_input={"file_path":str(OTHER/"sample.txt")})
  self.assertEqual(native.handle(d,self.home)["hookSpecificOutput"]["permissionDecision"],"deny")
 def test_owner_only_companion_denied(self):
  prefix=f'"{sys.executable.replace(chr(92),"/")}" -I -B "{(BASE/"slash-runtime/slash.py").as_posix()}" '
  for args in ("state clear --approved","--brief learn promote --approved","memory --global add test --approved","academy rollback","academy session resume"):
   d=dict(self.base,hook_event_name="PreToolUse",tool_name="Bash",tool_input={"command":prefix+args})
   self.assertEqual(native.handle(d,self.home)["hookSpecificOutput"]["permissionDecision"],"deny")
 def test_end_releases_only_own_writer(self):
  scope3.claim_writer(self.home,self.base,ROOT)
  other=dict(self.base,session_id="wrong-owner",hook_event_name="SessionStart")
  native.handle(other,self.home)
  native.handle(dict(other,hook_event_name="SessionEnd"),self.home)
  with self.assertRaises(ValueError):scope3.claim_writer(self.home,other,ROOT)
  native.handle(dict(self.base,hook_event_name="SessionEnd"),self.home)
  scope3.claim_writer(self.home,other,ROOT)
 def test_explicit_recovery_archives(self):
  scope3.claim_writer(self.home,self.base,ROOT)
  other=dict(self.base,session_id="recovery-session",hook_event_name="SessionStart")
  native.handle(other,self.home)
  res=native.handle(dict(other,hook_event_name="UserPromptSubmit",prompt="/slash:project recover after-stop"),self.home)
  self.assertIn("archived",res["reason"])
  self.assertEqual(len(list((self.home/"writer-recovery").glob("*.json"))),1)
  scope3.claim_writer(self.home,other,ROOT)
 def test_writer_latch(self):
  d=dict(self.base,session_id="writer-other",hook_event_name="SessionStart")
  native.handle(d,self.home)
  scope3.claim_writer(self.home,self.base,ROOT)
  with self.assertRaises(ValueError):scope3.claim_writer(self.home,d,ROOT)
  scope3.release_writer(self.home,d,ROOT)
  with self.assertRaises(ValueError):scope3.claim_writer(self.home,d,ROOT)
  scope3.release_writer(self.home,self.base,ROOT)
  scope3.claim_writer(self.home,d,ROOT)
 def test_other_project_cannot_stop_academy(self):
  token=native.authorize(dict(self.base,prompt=native.AUTH),self.home,ROOT,lambda:None)
  author.store(self.home,lambda s:author.begin(s,"one",7200,token),True)
  with self.assertRaises(ValueError):native.academy_owner_control(self.home,token,["session","stop"],OTHER)
 def test_cross_project_write_denied(self):
  d=dict(self.base,hook_event_name="PreToolUse",tool_name="Write",tool_input={"file_path":str(OTHER/"sample.txt")})
  self.assertEqual(native.handle(d,self.home)["hookSpecificOutput"]["permissionDecision"],"deny")
 def test_untracked_critic_inert(self):
  d=dict(self.base,session_id="stranger",agent_type="slash-critic",agent_id="agent-4",hook_event_name="SubagentStop",last_assistant_message="test")
  self.assertEqual(native.handle(d,self.home),{})
 def test_critic_cannot_write_even_with_hook_tool(self):
  d=dict(self.base,agent_type="slash-critic",agent_id="critic-fixture",hook_event_name="PreToolUse",tool_name="Write",tool_input={"file_path":str(ROOT/"test.py")})
  self.assertEqual(native.handle(d,self.home)["hookSpecificOutput"]["permissionDecision"],"deny")
 def test_hardlinked_file_denied(self):
  target=self.home/"fixture.txt";target.write_text("example")
  link=ROOT/"hardlink-fixture.txt"
  try:
   os.link(target,link)
   for tool in ("Read","Write"):
    d=dict(self.base,hook_event_name="PreToolUse",tool_name=tool,tool_input={"file_path":str(link)})
    self.assertEqual(native.handle(d,self.home)["hookSpecificOutput"]["permissionDecision"],"deny")
  finally:link.unlink(missing_ok=True)
 def test_project_billing_override_is_refused(self):
  local=ROOT/".claude/settings.local.json"
  local.parent.mkdir(exist_ok=True)
  local.write_text('{"env":{"ANTHROPIC_API_KEY":"invented-test-marker"}}',"utf8")
  try:
   with patch.object(author.subprocess,"run") as call:
    with self.assertRaisesRegex(ValueError,"Authentication override"):
     author.billing_guard(Path("fixture.exe"))
    call.assert_not_called()
  finally:local.unlink(missing_ok=True)
if __name__=="__main__":unittest.main(verbosity=2)
