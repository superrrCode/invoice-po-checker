import sqlite3, tempfile, unittest, threading
from pathlib import Path
from intakeguard import Intake, Page, Manifest, Retryable, TransferError, validate, demo_source, HttpSource
from fixture_api import make_server

def rec(id, amount=100, **overrides):
    return dict(id=id, amount_cents=amount, currency="USD", event_date="2026-12-28", **overrides)

class Source:
    def __init__(self,pages, failures=None):
        self.pages=pages
        self.failures=dict(failures or {})
        self.calls=[]
    def fetch(self,cursor):
        self.calls.append(cursor)
        if self.failures.get(cursor,0):
            self.failures[cursor]-=1
            raise Retryable("simulated upstream busy")
        return self.pages[cursor]

class IntakeTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/"intake.db"
        self.runner=Intake(self.db, sleep=lambda _:None)
    def tearDown(self): self.tmp.cleanup()
    def run_source(self, pages, manifest=Manifest(2,300), tenant="demo", batch="b", failures=None):
        s=Source(pages,failures)
        return self.runner.run(tenant,batch,s,manifest),s
    def test_two_pages(self):
        result,s=self.run_source({"start":Page([rec("a")],"p2"),"p2":Page([rec("b",200)],None)})
        self.assertEqual((result["status"],result["accepted"],result["accepted_cents"],result["pages"]),("COMPLETE",2,300,2))
        self.assertEqual(s.calls,["start","p2"])
    def test_replay_is_idempotent(self):
        pages={"start":Page([rec("a"),rec("b",200)],None)}
        r,_=self.run_source(pages)
        r2,s=self.run_source(pages)
        self.assertEqual(r,r2); self.assertEqual(s.calls,[])
    def test_identical_duplicate(self):
        r,_=self.run_source({"start":Page([rec("a"),rec("a"),rec("b",200)],None)})
        self.assertEqual((r["duplicate"],r["accepted"],r["status"]),(1,2,"COMPLETE"))
    def test_conflicting_duplicate(self):
        r,_=self.run_source({"start":Page([rec("a"),rec("a",999),rec("b",200)],None)})
        self.assertEqual((r["conflict"],r["accepted"],r["status"]),(1,2,"REVIEW"))
    def test_invalid_data_is_quarantined_without_raw_payload(self):
        bad=dict(rec("z"),amount_cents="SECRET-EXAMPLE")
        r,_=self.run_source({"start":Page([rec("a"),rec("b",200),bad],None)})
        self.assertEqual((r["invalid"],r["status"]),(1,"REVIEW"))
        self.assertNotIn("SECRET",str(r))
        with sqlite3.connect(self.db) as db:
            self.assertNotIn("SECRET"," ".join(db.iterdump()))
    def test_retry_recovers(self):
        r,s=self.run_source({"start":Page([rec("a"),rec("b",200)],None)},failures={"start":2})
        self.assertEqual(r["status"],"COMPLETE"); self.assertEqual(s.calls,["start"]*3)
    def test_resume_after_outage(self):
        pages={"start":Page([rec("a")],"p2"),"p2":Page([rec("b",200)],None)}
        r,s=self.run_source(pages,failures={"p2":10})
        self.assertEqual((r["status"],r["accepted"],r["pages"]),("PAUSED",1,1))
        self.runner=Intake(self.db,sleep=lambda _:None)
        r2,s2=self.run_source(pages)
        self.assertEqual(s2.calls,["p2"]); self.assertEqual((r2["status"],r2["accepted"]),("COMPLETE",2))
    def test_manifest_mismatch(self):
        r,_=self.run_source({"start":Page([rec("a")],None)})
        self.assertEqual(r["status"],"REVIEW")
        self.assertFalse(r["manifest_matches"])
    def test_tenant_isolation(self):
        p={"start":Page([rec("a"),rec("b",200)],None)}
        a,_=self.run_source(p,tenant="one")
        b,_=self.run_source(p,tenant="two")
        self.assertEqual((a["accepted"],b["accepted"]),(2,2))
    def test_cursor_cycle(self):
        r,_=self.run_source({"start":Page([rec("a")],"start")})
        self.assertEqual((r["status"],r["pages"],r["accepted"]),("PAUSED",0,0))
    def test_manifest_cannot_change_after_start(self):
        pages={"start":Page([rec("a")],"p2"),"p2":Page([rec("b",200)],None)}
        self.run_source(pages,failures={"p2":4})
        with self.assertRaises(TransferError): self.run_source(pages,manifest=Manifest(1,100))
    def test_validation_rejects_bool_dates_and_extra_data(self):
        self.assertIsNone(validate(rec("a")))
        for bad in [dict(rec("a"),amount_cents=True),dict(rec("a"),event_date="2026-02-30"),dict(rec("a"),customer_email="private@example.org"),rec("a", -1)]:
            self.assertIsNotNone(validate(bad))
    def test_local_http_recovery(self):
        with make_server(fail_p2=1) as server:
            worker=threading.Thread(target=server.serve_forever,daemon=True); worker.start()
            try:
                url=f"http://127.0.0.1:{server.server_port}/events"
                r=self.runner.run("demo","http",HttpSource(url),Manifest(2,300))
                self.assertEqual((r["status"],r["accepted"],r["duplicate"],r["retry_attempts"]),("COMPLETE",2,1,1))
            finally:
                server.shutdown(); worker.join()
    def test_source_demo(self):
        source,manifest=demo_source()
        r=self.runner.run("demo","demo",source,manifest)
        self.assertEqual((r["accepted"],r["duplicate"],r["invalid"],r["conflict"],r["status"]),(3,1,1,1,"REVIEW"))

if __name__=="__main__": unittest.main()
