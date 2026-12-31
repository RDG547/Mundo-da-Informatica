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
        self.assertEqual(m.parse_sitemap(xml), {u: '2026-11-28T12:00:00Z'})
        current = {u: {'lastmod': 'x', 'fingerprint': 'new'}}
        self.assertEqual(m.changed_urls({}, current), [u])
        self.assertEqual(m.changed_urls(current, current), [])
        self.assertEqual(m.changed_urls({u: {'lastmod': 'x', 'fingerprint': 'old'}}, current), [u])
        with self.assertRaises(ValueError):
            m.parse_sitemap(xml.replace(u.encode(), b'https://other.example/'))
        with self.assertRaises(ValueError):
            m.parse_sitemap(b'<html/>')

    def test_sitemap_accepts_growing_catalogue(self):
        def sitemap(total):
            urls = ''.join(f'<url><loc>{m.ORIGIN}/datasheet/x{i}</loc></url>' for i in range(total))
            return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + '</urlset>').encode()
        self.assertEqual(len(m.parse_sitemap(sitemap(1017))), 1017)
        with self.assertRaises(ValueError):
            m.parse_sitemap(sitemap(m.MAX_URLS + 1))
        with self.assertRaises(ValueError):
            m.parse_sitemap(sitemap(0))

    def test_reads_only_new_and_edited_pages_unless_full(self):
        same, edited, new = (m.ORIGIN + p for p in ('/bios/a', '/bios/b', '/bios/c'))
        previous = {same: {'lastmod': '1', 'fingerprint': 'fa'}, edited: {'lastmod': '1', 'fingerprint': 'fb'}}
        sitemap = {same: '1', edited: '2', new: '1'}
        read = []
        original = m.read_public_page
        m.read_public_page = lambda url, lastmod: read.append(url) or 'lido'
        try:
            entries, checked = m.build_entries(sitemap, previous, full=False)
            self.assertEqual((read, checked), ([edited, new], 2))
            self.assertEqual(entries[same], previous[same])
            self.assertEqual(m.changed_urls(previous, entries), [edited, new])
            read.clear()
            self.assertEqual(m.build_entries(sitemap, previous, full=True)[1], 3)
            self.assertEqual(read, [same, edited, new])
        finally:
            m.read_public_page = original

    def test_full_check_runs_once_per_commit_and_never_on_push(self):
        self.assertFalse(m.needs_full_check('push', 'b', 'a'))
        self.assertTrue(m.needs_full_check('schedule', 'b', 'a'))
        self.assertFalse(m.needs_full_check('schedule', 'b', 'b'))

    def test_old_state_format_is_not_resubmitted(self):
        u = m.ORIGIN + '/bios/a'
        commit, previous = m.load_state({u: 'fa'})
        self.assertEqual(commit, '')
        self.assertEqual(m.changed_urls(previous, {u: {'lastmod': '1', 'fingerprint': 'fa'}}), [])
        self.assertEqual(m.load_state({'version': 2, 'checked_commit': 'c', 'urls': previous}), ('c', previous))
        with self.assertRaises(ValueError):
            m.load_state([])

    def test_rate_limit_waits_less_than_downtime(self):
        answers = [(429, b'', {}), (503, b'', {}), (200, b'ok', {})]
        waits = []
        original_fetch, original_sleep = m.fetch, m.time.sleep
        m.fetch, m.time.sleep = lambda url: answers.pop(0), waits.append
        try:
            self.assertEqual(m.fetch_page(m.ORIGIN + '/x')[0], 200)
        finally:
            m.fetch, m.time.sleep = original_fetch, original_sleep
        self.assertEqual(waits, [5, 30])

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
