import unittest
from engine import CRM, qualify
class Tests(unittest.TestCase):
    def setUp(self):
        self.crm=CRM(':memory:')
        self.row=dict(company='Acme',domain='WWW.ACME.EXAMPLE',industry='software',employees=50,evidence='Hiring support engineers',source='https://acme.example/jobs',opt_out=False)
    def test_evidence_required(self):
        self.assertEqual(qualify(dict(self.row,evidence=''))['score'],0)
    def test_score_explained(self):
        r=qualify(self.row)
        self.assertEqual(r['score'],100)
        self.assertEqual(sum(x[1] for x in r['reasons']),100)
    def test_upsert_deduplicates_domain(self):
        a=self.crm.upsert(self.row)
        b=self.crm.upsert(dict(self.row,domain='https://acme.example/'))
        self.assertEqual(a,b)
        self.assertEqual(len(self.crm.list()),1)
    def test_optout_prevents_draft(self):
        i=self.crm.upsert(dict(self.row,opt_out=True))
        with self.assertRaises(ValueError): self.crm.draft(i)
    def test_no_approval_without_draft(self):
        i=self.crm.upsert(self.row)
        with self.assertRaises(ValueError): self.crm.approve(i)
    def test_optout_revokes_approval(self):
        i=self.crm.upsert(self.row)
        self.crm.draft(i)
        self.crm.approve(i)
        self.crm.upsert(dict(self.row,opt_out=True))
        self.assertEqual(self.crm.list()[0]['stage'],'Suppressed')
    def test_approval_is_export_only(self):
        i=self.crm.upsert(self.row)
        self.assertIn('Hiring support engineers',self.crm.draft(i))
        self.crm.approve(i)
        self.assertEqual(self.crm.list()[0]['stage'],'Approved')
    def test_bad_domain_rejected(self):
        with self.assertRaises(ValueError): self.crm.upsert(dict(self.row,domain='not a domain'))
if __name__=='__main__': unittest.main()
