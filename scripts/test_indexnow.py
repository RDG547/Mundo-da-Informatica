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

if __name__ == '__main__':
    unittest.main()
