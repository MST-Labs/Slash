import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fixture import ROOT
import engine3,antpath
class Efficiency(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.home=Path(self.tmp.name).resolve()
  self.base={"session_id":"fixture-session","agent_type":"slash","hook_event_name":"UserPromptSubmit"}
  self.path=self.home/"fixture-session.jsonl"
  self.d={**self.base,"transcript_path":str(self.path)}
 def write(self,rows):
  self.path.write_text("\n".join(json.dumps(r) for r in rows),"utf8")
 def test_zero_host_usage(self):
  self.write([{"type":"cost-state","totalCostUSD":0},{"type":"assistant","message":{"model":"<synthetic>"}}])
  r=engine3.meter(self.d,self.home);self.assertEqual(r["total"],0);self.assertEqual(r["messages"],0);self.assertEqual(r["status"],"Measured")
 def test_dedup_and_cache(self):
  keys=engine3.COUNTERS
  def row(mid,values):return {"type":"assistant","message":{"id":mid,"model":"claude","usage":dict(zip(keys,values))}}
  self.write([row("first",[10,3,200,2]),row("first",[10,8,200,2]),row("second",[5,4,0,9]),{"type":"cost-state","totalCostUSD":.2}])
  r=engine3.meter(self.d,self.home)
  self.assertEqual(r["messages"],2);self.assertEqual(r["total"],238);self.assertEqual(r["counters"]["output_tokens"],12)
 def test_invalid_reference(self):
  self.write([{"type":"cost-state","totalCostUSD":0}])
  self.assertEqual(engine3.meter(dict(self.d,session_id="different-session"),self.home)["status"],"Not measured")
 def test_partial_not_fake_total(self):
  self.write([{"type":"assistant","message":{"id":"a","model":"claude","usage":{"input_tokens":10}}}])
  self.assertEqual(engine3.meter(self.d,self.home)["status"],"Partial")
  self.assertNotIn("total",engine3.meter(self.d,self.home))
 def test_cost_only_cannot_claim_zero(self):
  self.write([{"type":"cost-state","totalCostUSD":25}])
  self.assertEqual(engine3.meter(self.d,self.home)["status"],"Partial")
  self.assertNotIn("total",engine3.meter(self.d,self.home))
 def test_host_models_without_counters_partial(self):
  self.write([{"type":"cost-state","totalCostUSD":0,"modelUsage":{"model":{}}}])
  self.assertEqual(engine3.meter(self.d,self.home)["status"],"Partial")
 def test_size_bound(self):
  self.write([{"type":"cost-state","totalCostUSD":0}])
  with patch.object(engine3,"MAX_TRANSCRIPT_BYTES",5):self.assertEqual(engine3.meter(self.d,self.home)["status"],"Not measured")
 def test_no_usage_evidence(self):
  self.write([{"type":"user","message":"sample"}])
  self.assertEqual(engine3.meter(self.d,self.home)["status"],"Not measured")
 def test_budget_owner_and_scope(self):
  d=dict(self.base,prompt="/slash:budget 10000")
  self.assertEqual(engine3.set_budget(self.home,d,10000),10000)
  self.assertEqual(engine3.budget(self.home,d),10000)
  self.assertIsNone(engine3.budget(self.home,dict(d,session_id="another-session")))
  with self.assertRaises(ValueError):engine3.set_budget(self.home,dict(d,agent_id="critic"),10000)
  with patch.object(engine3,"meter",return_value={"status":"Measured","total":8100}):self.assertIn("above 80%",engine3.budget_notice(self.home,d))
  with patch.object(engine3,"meter",return_value={"status":"Measured","total":10001}):self.assertIn("reached",engine3.budget_notice(self.home,d))
  engine3.set_budget(self.home,dict(d,prompt="/slash:budget clear"),None);self.assertIsNone(engine3.budget(self.home,d))
 def test_still_advisory(self):
  root=ROOT
  self.assertIn("actual host model unchanged",antpath.plan({},root,"change")["router"])
if __name__=="__main__":unittest.main(verbosity=2)
