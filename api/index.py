"""Sirf video aur photo search."""
import html, re
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse


def web(u):
    return isinstance(u, str) and u.startswith(("http://", "https://"))


def search(q, kind):
    from ddgs import DDGS
    try:
        return list(getattr(DDGS(), kind)(q, max_results=30, safesearch="on"))
    except Exception as e:
        print("Search error:", e)
        return []


def embed(url):
    m = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})", url)
    if m:
        return "https://www.youtube.com/embed/" + m[1]
    m = re.search(r"dailymotion\.com/video/(\w+)", url)
    return "https://www.dailymotion.com/embed/video/" + m[1] if m else ""


def card(r, kind):
    e = html.escape
    title = e(r.get("title") or "")
    link = 'target="_blank" rel="noreferrer"'
    if kind == "videos":
        page = r.get("content", "")
        if not web(page):
            return ""
        thumbs = r.get("images") or {}
        img = thumbs.get("medium") or thumbs.get("large") or ""
        pic = f'<img src="{e(img)}" alt="" loading="lazy">' if web(img) else ""
        player = embed(page)
        if player:
            # thumbnail par tap karte hi isi page par video chalega
            pic = f'<button class="play" data-src="{e(player)}">{pic}<b>▶ Play</b></button>'
        return f'<div>{pic}<p>{title}</p><a href="{e(page)}" {link}>Video kholo</a></div>'
    full, page = r.get("image", ""), r.get("url", "")
    if not web(full):
        return ""
    img = r.get("thumbnail") or full
    out = f'<div><a href="{e(full)}" {link}><img src="{e(img)}" alt="{title}" loading="lazy"></a><p>{title}</p>'
    out += f'<a href="{e(full)}" {link}>Full photo / save</a>'
    if web(page):
        out += f' | <a href="{e(page)}" {link}>Website</a>'
    return out + "</div>"


def render(q, kind, results):
    cards = "".join(card(r, kind) for r in results)
    if q and not cards:
        cards = "<p>Kuch nahi mila. Thodi der baad try karo.</p>"
    sel = lambda k: "selected" if k == kind else ""
    return f"""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Video Photo Search</title>
<style>body{{font:16px system-ui;max-width:40rem;margin:auto;padding:1rem}}
img,iframe{{width:100%;border:0;border-radius:8px}}iframe{{aspect-ratio:16/9}}
input,select,button{{font:inherit;padding:.5rem}}.play{{width:100%;padding:0;border:0;background:none;color:inherit}}
div{{margin-bottom:1.5rem}}</style>
<h1>Video / Photo Search</h1>
<form><input name="q" value="{html.escape(q)}" placeholder="Holi" required>
<select name="type"><option value="videos" {sel("videos")}>Video</option><option value="images" {sel("images")}>Photo</option></select>
<button>Search</button></form><br>{cards}
<script>
document.querySelectorAll(".play").forEach(b=>b.onclick=()=>{{
const f=document.createElement("iframe");f.src=b.dataset.src;f.allowFullscreen=true;
f.allow="autoplay; fullscreen";f.referrerPolicy="strict-origin-when-cross-origin";b.replaceWith(f)}});
</script>"""


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        args = parse_qs(urlparse(self.path).query)
        q = args.get("q", [""])[0].strip()
        kind = "images" if args.get("type", [""])[0] == "images" else "videos"
        body = render(q, kind, search(q, kind) if q else []).encode("utf-8", "replace")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)
