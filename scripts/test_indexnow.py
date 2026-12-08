import unittest
import indexnow as m

class IndexNowTests(unittest.TestCase):
    def test_only_public_same_host(self):
        self.assertTrue(m.allowed(m.ORIGIN + '/'))
        for url in ('https://other.example/', m.ORIGIN + '/admin', m.ORIGIN + '/login', m.ORIGIN + '/?token=x', m.ORIGIN + '/api/private', m.ORIGIN + '/bios/x/comments'):
            self.assertFalse(m.allowed(url), url)

    def test_sitemap_and_changes(self):
        u = m.ORIGIN + '/example'
        xml = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>' + u + '</loc><lastmod>2026-11-28T12:00:00Z</lastmod></url></urlset>').encode()
        current = m.parse_sitemap(xml)
        self.assertEqual(m.changed_urls({}, current), [u])
        self.assertEqual(m.changed_urls(current, current), [])
        self.assertEqual(m.changed_urls({u:'old'}, current), [u])
        with self.assertRaises(ValueError):
            m.parse_sitemap(xml.replace(u.encode(), b'https://other.example/'))
        with self.assertRaises(ValueError):
            m.parse_sitemap(b'<html/>')

    def test_fetch_page_retries_transient_failures(self):
        answers = [(502, b'', {}), OSError('timeout'), (200, b'<html></html>', {'Content-Type': 'text/html'})]
        def fake_fetch(url):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        original = m.fetch
        m.fetch = fake_fetch
        try:
            status, body, _ = m.fetch_page(m.ORIGIN + '/x', attempts=4, wait=0)
        finally:
            m.fetch = original
        self.assertEqual(status, 200)
        self.assertEqual(answers, [])

    def test_fetch_page_does_not_retry_real_errors(self):
        calls = []
        def fake_fetch(url):
            calls.append(url)
            return 404, b'', {}
        original = m.fetch
        m.fetch = fake_fetch
        try:
            status, _, _ = m.fetch_page(m.ORIGIN + '/x', attempts=4, wait=0)
        finally:
            m.fetch = original
        self.assertEqual(status, 404)
        self.assertEqual(len(calls), 1)

    def test_seo_fingerprint_ignores_tokens_and_counters(self):
        page = (b'<html><head><title>BIOS X</title><meta name="description" content="Arquivo da BIOS X">'
                b'<meta name="csrf-token" content="AAA"><link rel="canonical" href="https://x/bios/x"></head>'
                b'<body><h1>BIOS X</h1><span>136 visualiza\xc3\xa7\xc3\xb5es</span></body></html>')
        same = page.replace(b'AAA', b'BBB').replace(b'136', b'137')
        base = m.seo_fingerprint('2026-12-01', page)
        self.assertEqual(base, m.seo_fingerprint('2026-12-01', same))
        self.assertNotEqual(base, m.seo_fingerprint('2026-12-07', page))
        self.assertNotEqual(base, m.seo_fingerprint('2026-12-01', page.replace(b'Arquivo da BIOS X', b'Download da BIOS X')))
        self.assertNotEqual(base, m.seo_fingerprint('2026-12-01', page.replace(b'<title>BIOS X', b'<title>BIOS X novo')))

if __name__ == '__main__':
    unittest.main()
