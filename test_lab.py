import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=str(Path(self.tmp.name)/"test.db")
        self.call("build","v1","synthetic-artifact")
    def call(self,*args,ok=True):
        r=subprocess.run([sys.executable,str(Path(__file__).with_name("lab.py")),"--db",self.db,*map(str,args)],capture_output=True,text=True)
        self.assertEqual(r.returncode,0 if ok else 2,r.stderr)
        if ok: return json.loads(r.stdout)
        return r.stderr
    def scenario(self):
        self.call("case","v1","total","100")
    def run_case(self,observed="100",build="v1"):
        return self.call("run",build,"total",observed,"manual fixture")["seq"]
    def bug(self,severity="blocking",build="v1"):
        self.call("defect",build,"D1","total",severity,"open test fixture; compare total")
    def view(self): return self.call("report","v1")
    def test_empty_gate(self):
        self.assertEqual(self.view()["reasons"],["NO_CASES"])
        self.call("approve","v1",ok=False)
    def test_missing_case(self):
        self.scenario(); self.assertEqual(self.view()["cases"][0]["status"],"MISSING")
    def test_pass(self):
        self.scenario(); self.run_case(); self.assertTrue(self.view()["ready"])
    def test_failed_latest(self):
        self.scenario(); self.run_case(); self.run_case("99")
        self.assertEqual(self.view()["cases"][0]["status"],"FAIL")
    def test_latest_correct(self):
        self.scenario(); self.run_case("99"); self.run_case()
        self.assertTrue(self.view()["ready"])
    def test_open_blocks(self):
        self.scenario(); self.run_case(); self.bug()
        self.assertIn("OPEN_BLOCKERS",self.view()["reasons"])
    def test_minor_disclosed(self):
        self.scenario(); self.run_case(); self.bug("minor")
        self.assertTrue(self.view()["ready"]); self.assertIsNone(self.view()["defects"][0]["closed_by"])
    def test_old_pass_not_fix(self):
        self.scenario(); old=self.run_case(); self.bug()
        self.call("close","v1","D1",old,ok=False)
    def test_wrong_new_fail_not_fix(self):
        self.scenario(); self.bug(); seq=self.run_case("99")
        self.call("close","v1","D1",seq,ok=False)
    def test_later_failure_prevents_old_pass(self):
        self.scenario(); self.bug(); seq=self.run_case(); self.run_case("99")
        self.call("close","v1","D1",seq,ok=False)
    def test_fresh_pass_closes(self):
        self.scenario(); self.bug(); seq=self.run_case()
        self.call("close","v1","D1",seq)
        self.assertEqual(self.view()["defects"][0]["closed_by"],seq)
        self.assertTrue(self.view()["ready"])
    def test_reopen(self):
        self.scenario(); self.bug(); seq=self.run_case(); self.call("close","v1","D1",seq)
        self.run_case("99"); self.run_case()
        self.assertIn("OPEN_BLOCKERS",self.view()["reasons"])
    def test_no_cross_build_evidence(self):
        self.scenario(); self.bug(); self.call("build","v2","other"); self.call("case","v2","total","100")
        seq=self.run_case(build="v2")
        self.call("close","v1","D1",seq,ok=False)
        self.assertEqual(self.view()["cases"][0]["status"],"MISSING")
    def test_approved_frozen(self):
        self.scenario(); self.run_case(); self.call("approve","v1")
        self.assertEqual(self.view()["build"]["approved"],1)
        self.call("run","v1","total","99","later",ok=False)
        self.call("case","v1","other","x",ok=False)
        self.call("defect","v1","D1","total","blocking","test",ok=False)
    def test_duplicate_case_not_changed(self):
        self.scenario(); self.call("case","v1","total","99",ok=False)
        self.assertEqual(self.view()["cases"][0]["expected"],"100")
    def test_unknown_case_fk_and_rollback(self):
        self.call("run","v1","missing","x","note",ok=False)
        self.assertFalse(self.view()["cases"])
    def test_nonempty(self):
        self.call("case","v1","  ","x",ok=False)
        self.assertFalse(self.view()["cases"])
    def test_injection_literal(self):
        self.call("case","v1","x'; DROP TABLE cases;--","x")
        self.assertEqual(len(self.view()["cases"]),1)
    def test_approve_gate_no_partial_write(self):
        self.scenario();self.call("approve","v1",ok=False)
        self.assertEqual(self.view()["build"]["approved"],0)
    def test_other_case_cannot_close(self):
        self.scenario(); self.bug();self.run_case()
        self.call("case","v1","different","ok")
        seq=self.call("run","v1","different","ok","unrelated")["seq"]
        self.call("close","v1","D1",seq,ok=False)
    def test_race_approval_vs_failure(self):
        self.scenario();self.run_case()
        base=[sys.executable,str(Path(__file__).with_name("lab.py")),"--db",self.db]
        a=subprocess.Popen(base+["approve","v1"],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        b=subprocess.Popen(base+["run","v1","total","99","race"],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        a.communicate(timeout=15);b.communicate(timeout=15)
        self.assertIn((a.returncode,b.returncode),[(0,2),(2,0)])
        view=self.view()
        self.assertEqual(view["build"]["approved"],int(a.returncode==0))
        self.assertEqual(view["ready"],a.returncode==0)
    def test_distinct_required_cases(self):
        self.scenario();self.run_case();self.call("case","v1","other","ok")
        self.assertFalse(self.view()["ready"])

if __name__=="__main__": unittest.main()
