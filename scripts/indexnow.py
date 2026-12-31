"""Notify IndexNow of changed public URLs. No private API credentials required."""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
import urllib.error
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / 'indexnow-config.json').read_text())
ORIGIN = 'https://' + CONFIG['host']
KEY = CONFIG['key']
KEY_URL = ORIGIN + '/' + KEY + '.txt'
STATE = Path('.indexnow-state/state.json')
NS = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
MAX_URLS = 10_000  # limite de URLs por envio do IndexNow
BLOCKED = ('/admin', '/api/', '/auth', '/login', '/register', '/logout', '/profile', '/download/', '/area-vip', '/debug/', '/setup', '/.lovable/', '/checkout', '/pix-checkout')

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = urllib.request.build_opener(NoRedirect())

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'SiteOwner-IndexNow/1.0', 'Cache-Control': 'no-cache'})
    try:
        with OPENER.open(req, timeout=25) as response:
            data = response.read(8_000_001)
            if len(data) > 8_000_000:
                raise ValueError('Response too large')
            return response.status, data, response.headers
    except urllib.error.HTTPError as error:
        return error.code, b'', error.headers

TRANSIENT_STATUSES = {429, 500, 502, 503, 504}

def fetch_page(url, attempts=8, wait=30, limited_wait=5):
    """Busca uma página pública, repetindo em falhas temporárias.

    Todo deploy no Render dispara este envio no mesmo minuto em que o servidor
    é trocado. Como o serviço usa disco persistente, o Render para a instância
    antiga antes de subir a nova, e o site fica fora do ar por cerca de 1 minuto.
    Por isso espera até ~3,5 minutos pela volta; só então a falha é tratada como real.
    No 429 (limite de acessos do site) a espera é curta: o limite é contado por
    servidor do Cloudflare, e a tentativa seguinte costuma sair por outro.
    """
    for attempt in range(attempts):
        try:
            status, body, headers = fetch(url)
        except OSError:
            status, body, headers = 0, b'', {}
        if status not in TRANSIENT_STATUSES and status != 0:
            return status, body, headers
        if attempt < attempts - 1:
            time.sleep(limited_wait if status == 429 else wait)
    return status, body, headers

SEO_PATTERNS = (
    rb'<title[^>]*>(.*?)</title>',
    rb'<meta\b[^>]*name=["\'](?:description|robots)["\'][^>]*>',
    rb'<link\b[^>]*rel=["\']canonical["\'][^>]*>',
    rb'<meta\b[^>]*property=["\']og:(?:title|description|image|url)["\'][^>]*>',
    rb'<h1\b[^>]*>(.*?)</h1>',
)

def seo_fingerprint(lastmod, html):
    """Impressão digital do que importa para os buscadores.

    O HTML completo muda a cada acesso (token CSRF, contador de visualizações),
    então não serve para detectar mudança. Usa o lastmod do sitemap (muda quando
    o post é editado) mais título, descrição, robots, canônico, Open Graph e H1
    (mudam quando os templates de SEO mudam).
    """
    parts = [lastmod.encode('utf-8')]
    for pattern in SEO_PATTERNS:
        parts.extend(re.sub(rb'\s+', b' ', match.group(0)).strip()
                     for match in re.finditer(pattern, html, re.I | re.S))
    return hashlib.sha256(b'\n'.join(parts)).hexdigest()

def allowed(url):
    u = urllib.parse.urlsplit(url)
    path = urllib.parse.unquote(u.path).lower()
    return (u.scheme == 'https' and u.netloc == CONFIG['host']
            and bool(u.path) and not u.query and not u.fragment
            and not path.startswith(BLOCKED) and not path.endswith('/comments')
            and '..' not in path.split('/'))

def parse_sitemap(data):
    root = ET.fromstring(data)
    if root.tag != NS + 'urlset':
        raise ValueError('Expected sitemap urlset')
    result = {}
    for item in root.findall(NS + 'url'):
        url = (item.findtext(NS + 'loc') or '').strip()
        if not allowed(url):
            raise ValueError('Unexpected non-public or foreign sitemap URL: ' + url)
        result[url] = (item.findtext(NS + 'lastmod') or '').strip()
    if not result or len(result) > MAX_URLS:
        raise ValueError('Empty or unexpectedly large sitemap; review before submitting')
    return result

def changed_urls(previous, current):
    return sorted(url for url, entry in current.items()
                  if previous.get(url, {}).get('fingerprint') != entry['fingerprint'])

def load_state(data):
    """Devolve (commit da última verificação completa, páginas conhecidas)."""
    if not isinstance(data, dict):
        raise ValueError('Invalid submission state')
    if data.get('version') == 2:
        return data['checked_commit'], data['urls']
    # Formato antigo: {url: impressão digital}, sem o lastmod.
    return '', {url: {'lastmod': None, 'fingerprint': fingerprint} for url, fingerprint in data.items()}

def needs_full_check(event, commit, checked_commit):
    """Relê o site inteiro só na primeira execução agendada depois de cada commit.

    Título, descrição e demais tags só mudam sem alterar o lastmod quando o código
    muda. No push o Render ainda está trocando a versão, então a leitura completa
    fica para a execução agendada; fora isso basta ler páginas novas ou editadas.
    """
    return event != 'push' and commit != checked_commit

def read_public_page(url, lastmod):
    if CONFIG['mode'] != 'html':
        return lastmod
    status, html, headers = fetch_page(url)
    if status != 200 or 'text/html' not in headers.get('Content-Type', '').lower():
        raise RuntimeError(f'Public page not available (HTTP {status}): {url}')
    if 'noindex' in headers.get('X-Robots-Tag', '').lower():
        raise RuntimeError('Public page is noindex: ' + url)
    if re.search(rb'<meta\b[^>]*name=["\']robots["\'][^>]*content=["\'][^"\']*noindex', html, re.I):
        raise RuntimeError('Public HTML is noindex: ' + url)
    return seo_fingerprint(lastmod, html)

def build_entries(sitemap, previous, full):
    """Lê as páginas necessárias e reaproveita o registro das que não mudaram."""
    entries, checked = {}, 0
    for url, lastmod in sitemap.items():
        known = previous.get(url)
        if not full and lastmod and known and known['lastmod'] == lastmod:
            entries[url] = known
            continue
        entries[url] = {'lastmod': lastmod, 'fingerprint': read_public_page(url, lastmod)}
        checked += 1
    return entries, checked

def verify_key():
    for attempt in range(8):
        try:
            status, body, _ = fetch(KEY_URL)
            if status == 200 and body.decode('utf-8').strip() == KEY:
                return
        except (OSError, UnicodeError):
            pass
        if attempt < 7:
            time.sleep(30)
    raise RuntimeError('Production key not yet available; no notification sent')

def main():
    verify_key()
    status, body, _ = fetch_page(ORIGIN + '/robots.txt')
    if status != 200:
        raise RuntimeError('robots.txt unavailable')
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(body.decode('utf-8').splitlines())
    status, body, _ = fetch_page(ORIGIN + '/sitemap.xml')
    if status != 200:
        raise RuntimeError('Sitemap unavailable')
    sitemap = parse_sitemap(body)
    for url in sitemap:
        if not robots.can_fetch('Bingbot', url):
            raise RuntimeError('Sitemap URL disallowed by robots.txt: ' + url)
    checked_commit, previous = load_state(json.loads(STATE.read_text()) if STATE.exists() else {})
    commit = os.environ.get('GITHUB_SHA', '')
    full = needs_full_check(os.environ.get('GITHUB_EVENT_NAME', ''), commit, checked_commit)
    current, checked = build_entries(sitemap, previous, full)
    print('Sitemap:', len(sitemap), 'páginas | lidas agora:', checked, '(completa)' if full else '(só novas e editadas)')
    pending = changed_urls(previous, current)
    # Only notify confirmed removals of previously public URLs.
    for url in sorted(previous.keys() - current.keys()):
        if not allowed(url) or not robots.can_fetch('Bingbot', url):
            continue
        status, _, _ = fetch(url)
        if status in (404, 410, 301, 308):
            pending.append(url)
        elif status == 200 or status >= 500 or status == 429:
            current[url] = previous[url]
    if pending:
        if len(pending) > MAX_URLS:
            raise ValueError('Unexpected submission size')
        payload = json.dumps({'host': CONFIG['host'], 'key': KEY, 'keyLocation': KEY_URL, 'urlList': pending}).encode('utf-8')
        req = urllib.request.Request('https://api.indexnow.org/indexnow', data=payload, headers={'Content-Type': 'application/json; charset=utf-8', 'User-Agent': 'SiteOwner-IndexNow/1.0'}, method='POST')
        with OPENER.open(req, timeout=30) as response:
            if response.status not in (200, 202):
                raise RuntimeError('Unexpected IndexNow status: ' + str(response.status))
            print('IndexNow HTTP', response.status, '| URLs accepted for processing:', len(pending))
            for url in pending:
                print('  enviada:', url)
    else:
        print('No changed public URLs; no IndexNow notification sent.')
    STATE.parent.mkdir(parents=True, exist_ok=True)
    state = {'version': 2, 'checked_commit': commit if full else checked_commit, 'urls': current}
    STATE.write_text(json.dumps(state, sort_keys=True), encoding='utf-8')

if __name__ == '__main__':
    main()
