import unittest
from engine import CRM
from verify import fetch_text, public_address, quote_on_page


def resolves_to(address):
    return lambda *a, **k: [(None, None, None, None, (address, 443))]


class VerifyTests(unittest.TestCase):
    def test_private_addresses_are_refused(self):
        for address in ('127.0.0.1', '10.0.0.5', '169.254.169.254', '192.168.1.1', '::1'):
            with self.assertRaises(ValueError):
                public_address('x.example', 443, resolves_to(address))

    def test_redirect_is_followed_and_scripts_ignored(self):
        pages = {'https://a.example/': (302, '/jobs', b''),
                 'https://a.example/jobs': (200, None, b'<script>secret words here</script><p>We are hiring</p>')}
        self.assertEqual(fetch_text('https://a.example/', pages.get).strip(), 'We are hiring')

    def test_quote_needs_whole_words_in_order(self):
        self.assertTrue(quote_on_page('Hiring support engineers', 'We are HIRING support\n engineers!'))
        self.assertFalse(quote_on_page('hiring support engineers', 'engineers support hiring'))
        self.assertFalse(quote_on_page('we are', 'we are'))

    def test_score_rises_only_after_a_successful_check(self):
        crm = CRM(':memory:')
        row = dict(company='Acme', domain='acme.example', industry='software', employees=50,
                   evidence='Hiring support engineers', source='https://acme.example/jobs')
        i = crm.upsert(row)
        self.assertEqual(crm.list()[0]['score'], 70)
        self.assertTrue(crm.verify(i, fetch=lambda url: 'We are hiring support engineers.'))
        self.assertEqual(crm.list()[0]['score'], 100)
        crm.upsert(dict(row, evidence='Something else entirely'))
        self.assertLess(crm.list()[0]['score'], 75)
