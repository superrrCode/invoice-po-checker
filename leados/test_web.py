import unittest
from web import render
from engine import CRM
class WebTests(unittest.TestCase):
    def test_account_visible_and_escaped(self):
        c=CRM(':memory:')
        c.upsert(dict(company='<script>bad</script>',domain='test.example',industry='software',employees=22,evidence='Hiring support',source='https://test.example/jobs'))
        page=render(c)
        self.assertIn('&lt;script&gt;bad&lt;/script&gt;',page)
        self.assertNotIn('<script>bad</script>',page)
        self.assertIn('100',page)
    def test_suppressed_account_cannot_draft_from_ui(self):
        c=CRM(':memory:')
        c.upsert(dict(company='Opted out',domain='test.example',industry='software',employees=22,evidence='Hiring support',source='https://test.example/jobs',opt_out=True))
        page=render(c)
        self.assertIn('Suppressed',page)
        self.assertNotIn('value="draft"',page)
