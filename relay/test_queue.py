import concurrent.futures as cf
import tempfile, pathlib, unittest
from relay import Queue, Conflict
class QueueTests(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.path=str(pathlib.Path(self.d.name)/'test.db')
        self.now=100
        self.q=Queue(self.path,clock=lambda:self.now)
    def test_heartbeat_keeps_a_long_task(self):
        i=self.q.submit('task',{}); a=self.q.claim('a',lease_seconds=5)
        self.now+=4; self.q.heartbeat(i,a['token'],lease_seconds=5)
        self.now+=4
        self.assertIsNone(self.q.claim('b'))
        self.q.finish(i,a['token'],{'ok':True})
    def test_heartbeat_cannot_revive_an_expired_lease(self):
        i=self.q.submit('task',{}); a=self.q.claim('a',lease_seconds=5)
        self.now+=6
        with self.assertRaises(Conflict): self.q.heartbeat(i,a['token'])
    def test_failure_retries_then_dies(self):
        i=self.q.submit('task',{},max_attempts=2)
        a=self.q.claim('a'); self.assertEqual(self.q.fail(i,a['token'],'timeout'),'queued')
        with self.assertRaises(Conflict): self.q.finish(i,a['token'],{})
        b=self.q.claim('b'); self.assertEqual(self.q.fail(i,b['token'],'timeout'),'dead')
        self.assertIsNone(self.q.claim('c'))
    def test_duplicate_submission(self):
        self.assertEqual(self.q.submit('job-1',{'role':'AI Engineer'}),self.q.submit('job-1',{'role':'AI Engineer'}))
        self.assertEqual(len(self.q.list()),1)
    def test_conflicting_payload_rejected(self):
        self.q.submit('job-1',{'role':'AI Engineer'})
        with self.assertRaises(Conflict): self.q.submit('job-1',{'role':'Other'})
    def test_concurrent_claim_only_one(self):
        self.q.submit('task',{})
        with cf.ThreadPoolExecutor(max_workers=12) as ex:
            claims=list(ex.map(lambda i:self.q.claim(str(i),lease_seconds=10),range(12)))
        self.assertEqual(sum(x is not None for x in claims),1)
    def test_expiry_and_stale_worker(self):
        i=self.q.submit('task',{})
        a=self.q.claim('a',lease_seconds=5)
        self.now+=6
        b=self.q.claim('b',lease_seconds=5)
        self.assertEqual(b['id'],i)
        self.assertEqual(b['attempts'],2)
        with self.assertRaises(Conflict): self.q.finish(a['id'],a['token'],{'bad':True})
        self.q.finish(b['id'],b['token'],{'ok':True})
        self.assertEqual(self.q.list()[0]['state'],'done')
    def test_review_gate(self):
        i=self.q.submit('task',{},review=True)
        a=self.q.claim('a')
        self.q.finish(i,a['token'],{'draft':'review only'})
        self.assertEqual(self.q.list()[0]['state'],'review')
        self.q.review(i,False)
        self.assertEqual(self.q.list()[0]['state'],'rejected')
    def test_approval_without_result_rejected(self):
        i=self.q.submit('task',{},review=True)
        with self.assertRaises(Conflict): self.q.review(i,True)
    def test_retry_limit(self):
        self.q.submit('task',{},max_attempts=2)
        self.q.claim('a',lease_seconds=1)
        self.now+=2
        self.q.claim('b',lease_seconds=1)
        self.now+=2
        self.assertIsNone(self.q.claim('c'))
        self.assertEqual(self.q.list()[0]['state'],'dead')
    def test_approved_review_has_audit(self):
        i=self.q.submit('task',{},review=True)
        a=self.q.claim('a')
        self.q.finish(i,a['token'],{'draft':'content'})
        self.q.review(i,True)
        self.assertEqual(self.q.list()[0]['state'],'done')
        self.assertEqual([e['kind'] for e in self.q.events(i)],['submitted','claimed','completed','approved'])
    def test_success_replay_only_committed_once(self):
        i=self.q.submit('task',{})
        a=self.q.claim('a')
        self.q.finish(i,a['token'],{'ok':True})
        self.q.finish(i,a['token'],{'ok':True})
        self.assertEqual(sum(e['kind']=='completed' for e in self.q.events(i)),1)
        with self.assertRaises(Conflict): self.q.finish(i,a['token'],{'ok':False})
    def test_expired_lease_cannot_finish_before_reclaim(self):
        i=self.q.submit('task',{})
        a=self.q.claim('a',lease_seconds=1)
        self.now+=2
        with self.assertRaises(Conflict): self.q.finish(i,a['token'],{})
