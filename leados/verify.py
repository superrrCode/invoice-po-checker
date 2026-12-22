"""Fetch a public page and check that a quoted signal really appears on it.

The URL comes from a user, so the fetch refuses private addresses (SSRF):
the host is resolved once, every address must be public, and the connection
goes to that checked address. Redirects are followed by hand and re-checked.
"""
import http.client
import ipaddress
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

LIMIT = 1_000_000


def public_address(host, port, resolve=socket.getaddrinfo):
    addresses = [info[4][0] for info in resolve(host, port, type=socket.SOCK_STREAM)]
    if not addresses or not all(ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError('Source must be a public web address')
    return addresses[0]


def _get(url):
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise ValueError('Source must be an http or https link')
    secure = parts.scheme == 'https'
    port = parts.port or (443 if secure else 80)
    if port not in (80, 443):
        raise ValueError('Only standard web ports are allowed')
    address = public_address(parts.hostname, port)
    conn = http.client.HTTPConnection(parts.hostname, port, timeout=10)
    sock = socket.create_connection((address, port), timeout=10)
    conn.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname) if secure else sock
    try:
        path = (parts.path or '/') + ('?' + parts.query if parts.query else '')
        conn.request('GET', path, headers={'User-Agent': 'LeadOS-source-check', 'Accept': 'text/html'})
        response = conn.getresponse()
        return response.status, response.getheader('Location'), response.read(LIMIT)
    finally:
        conn.close()


def fetch_text(url, get=_get):
    try:
        for _ in range(4):
            status, location, body = get(url)
            if status in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            if status != 200:
                raise ValueError(f'Source returned status {status}')
            return visible_text(body.decode('utf-8', 'replace'))
        raise ValueError('Too many redirects')
    except (OSError, http.client.HTTPException) as err:
        raise ValueError(f'Could not reach the source: {type(err).__name__}') from err


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in ('script', 'style')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def visible_text(html):
    parser = _Text()
    parser.feed(html)
    return ' '.join(parser.parts)


def quote_on_page(quote, page):
    """Exact words in order, ignoring case, spacing and punctuation."""
    clean = lambda s: ' '.join(re.findall(r'\w+', s.lower()))
    wanted = clean(quote)
    return len(wanted.split()) >= 3 and f' {wanted} ' in f' {clean(page)} '
