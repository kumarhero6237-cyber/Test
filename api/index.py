"""Search bot: search -> har page visit -> video dhoondo -> list dikhao.
Install: pip install ddgs requests beautifulsoup4
Chalao:  python searchbot.py   phir browser mein http://127.0.0.1:8000
"""
import html, ipaddress, re, socket
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

UA = "SearchBot/1.0 (personal use)"
MEDIA = re.compile(r"\.(mp4|webm|m4v)(\?|$)", re.I)

def public(url):
    """Sirf public http(s) address."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        return all(ipaddress.ip_address(a[4][0]).is_global
                   for a in socket.getaddrinfo(p.hostname, None))
    except (OSError, ValueError):
        return False

def fetch(url):
    for _ in range(4):
        if not public(url):
            return None, url
        r = requests.get(url, headers={"User-Agent": UA}, timeout=8,
                         stream=True, allow_redirects=False)
        if r.is_redirect:
            url = urljoin(url, r.headers["location"])
            continue
        return r, url
    return None, url

def allowed(url):
    """robots.txt mana kare to page visit nahi karna."""
    try:
        r, _ = fetch(urljoin(url, "/robots.txt"))
        if r is None or r.status_code >= 500 or r.status_code in (401, 403):
            return False
        if r.status_code != 200:
            return True
        rp = RobotFileParser()
        rp.parse(r.text.splitlines())
        return rp.can_fetch(UA, url)
    except requests.RequestException:
        return False

def analyse(page, base):
    """Page ke HTML se (direct video files, embed players) nikalo."""
    soup = BeautifulSoup(page, "html.parser")
    files, embeds = [], []
    for t in soup.select("video[src], video source[src], a[href]"):
        u = urljoin(base, t.get("src") or t.get("href"))
        if MEDIA.search(u):
            files.append(u)
    for t in soup.select('meta[property^="og:video"]'):
        u = urljoin(base, t.get("content", ""))
        if MEDIA.search(u):
            files.append(u)
    for t in soup.select("iframe[src]"):
        u = urljoin(base, t["src"])
        if re.search(r"youtube(-nocookie)?\.com/embed|player\.vimeo|dailymotion\.com/(embed|player)", u):
            embeds.append(u)
    web = lambda l: [u for u in dict.fromkeys(l) if urlparse(u).scheme in ("http", "https")][:3]
    return web(files), web(embeds)

def visit(item):
    title, url = item
    out = {"title": title, "url": url, "files": [], "embeds": []}
    try:
        if allowed(url):
            r, final = fetch(url)
            if r is not None and r.ok and "html" in r.headers.get("content-type", ""):
                data = r.raw.read(2_000_000, decode_content=True)
                out["files"], out["embeds"] = analyse(data, final)
    except Exception as e:
        print("Skip:", url, e)
    return out

def search(q):
    from ddgs import DDGS
    found = {}
    for kind, key in (("videos", "content"), ("text", "href")):
        try:
            for x in getattr(DDGS(), kind)(q, max_results=8, safesearch="on"):
                if x.get(key, "").startswith(("http://", "https://")):
                    found.setdefault(x[key], x.get("title") or x[key])
        except Exception as e:
            print("Search error:", e)
    with ThreadPoolExecutor(8) as pool:
        res = list(pool.map(visit, [(t, u) for u, t in found.items()]))
    return sorted(res, key=lambda r: (not r["files"], not r["embeds"]))

def render(q, results):
    e = html.escape
    out = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
           '<style>body{font:16px system-ui;max-width:40rem;margin:auto;padding:1rem}'
           'video,iframe{width:100%;aspect-ratio:16/9;border:0}input{font:inherit;width:70%}</style>'
           f'<h1>Search Bot</h1><form><input name="q" value="{e(q)}" placeholder="Holi video"> <button>Search</button></form>']
    if q and not results:
        out.append("<p>Kuch nahi mila. Thodi der baad try karo.</p>")
    for r in results:
        out.append(f'<hr><h3>{e(r["title"])}</h3><a href="{e(r["url"])}" target="_blank" rel="noreferrer">Page kholo</a>')
        for f in r["files"]:
            out.append(f'<video controls preload="none" src="{e(f)}"></video><a href="{e(f)}" download target="_blank" rel="noreferrer">Download / video kholo</a>')
        for f in r["embeds"][:1]:
            out.append(f'<iframe src="{e(f)}" loading="lazy" allowfullscreen></iframe>')
    return "".join(out)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        q = parse_qs(urlparse(self.path).query).get("q", [""])[0].strip()
        body = render(q, search(q) if q else []).encode("utf-8", "replace")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    print("Kholo: http://127.0.0.1:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()


class handler(Handler):
    """Vercel isi naam ko chalata hai."""
