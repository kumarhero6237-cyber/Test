"""Search bot: web search -> har site visit -> content milte hi dikhao."""
import ipaddress, json, re, socket
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

UA = "SearchBot/1.0 (personal use)"
MEDIA = re.compile(r"\.(mp4|webm|m4v)(\?|$)", re.I)
PLAYER = re.compile(r"youtube(-nocookie)?\.com/embed|player\.vimeo|dailymotion\.com/(embed|player)")

def web(u):
    return isinstance(u, str) and u.startswith(("http://", "https://"))

def public(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        return all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(p.hostname, None))
    except (OSError, ValueError):
        return False

def fetch(url):
    for _ in range(4):
        if not public(url):
            break
        r = requests.get(url, headers={"User-Agent": UA}, timeout=6, stream=True, allow_redirects=False)
        if not r.is_redirect:
            return r, url
        url = urljoin(url, r.headers["location"])
    return None, url

def allowed(url):
    r, _ = fetch(urljoin(url, "/robots.txt"))
    if r is None or r.status_code >= 500 or r.status_code in (401, 403):
        return False
    if r.status_code != 200:
        return True
    rp = RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(UA, url)

def analyse(page, base):
    soup = BeautifulSoup(page, "html.parser")
    files, players = [], []
    for t in soup.select('video[src], video source[src], a[href], meta[property^="og:video"]'):
        u = urljoin(base, t.get("src") or t.get("href") or t.get("content") or "")
        if MEDIA.search(u):
            files.append(u)
    for t in soup.select('iframe[src], meta[property^="og:video"]'):
        u = urljoin(base, t.get("src") or t.get("content") or "")
        if PLAYER.search(u):
            players.append(u)
    og = soup.select_one('meta[property="og:image"]')
    image = urljoin(base, og.get("content", "")) if og else ""
    clean = lambda l: [u for u in dict.fromkeys(l) if web(u)][:6]
    return {"files": clean(files), "players": clean(players), "image": image if web(image) else ""}

def visit(url):
    try:
        if allowed(url):
            r, final = fetch(url)
            if r is not None and r.ok and "html" in r.headers.get("content-type", ""):
                return analyse(r.raw.read(1_500_000, decode_content=True), final)
    except Exception as e:
        print("Skip:", url, e)
    return {"files": [], "players": [], "image": ""}

def run(job):
    from ddgs import DDGS
    method, words, page = job
    extra = {"backend": "google,brave,bing,duckduckgo,yahoo,mojeek"} if method == "text" else {}
    try:
        return method, list(getattr(DDGS(timeout=8), method)(
            words, max_results=50, page=page, safesearch="on", **extra))
    except Exception as e:
        print("Search error:", job, e)
        return method, []

def search(q, kind):
    if kind == "images":
        jobs = [("images", q, p) for p in (1, 2)]
    else:
        extras = ["video", "video download", "hd video", "status video", "free stock video",
                  "video clips", "video song", "footage"]
        jobs = [("videos", q, 1), ("videos", q, 2)]
        jobs += [("text", q + " " + x, p) for x in extras for p in (1, 2)]
    with ThreadPoolExecutor(6) as pool:
        batches = list(pool.map(run, jobs))
    out, seen, sites = [], set(), {}
    pages = 0
    for method, found in batches:
        for x in found:
            url = x.get("content") or x.get("href") or x.get("url")
            full = x.get("image", "")
            key = full if method == "images" else url
            if not web(url) or "wikipedia.org" in url or key in seen:
                continue
            seen.add(key)
            if method == "text":
                # ek site se 2 page tak, taaki zyada alag websites aayein
                site = urlparse(url).netloc.removeprefix("www.")
                if sites.get(site, 0) >= 2 or pages >= 90:
                    continue
                sites[site] = sites.get(site, 0) + 1
                pages += 1
            thumbs = x.get("images") or {}
            out.append({"url": url, "title": x.get("title") or url, "full": full,
                        "thumb": x.get("thumbnail") or thumbs.get("medium", ""),
                        "visit": method == "text"})
    print("Results:", len(out), "websites:", len(sites))
    return out

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Search Bot</title>
<style>body{font:16px system-ui;max-width:40rem;margin:auto;padding:1rem}
img,video,iframe{width:100%;border:0;border-radius:8px}iframe{aspect-ratio:16/9}
input,select,button{font:inherit;padding:.5rem}a{display:inline-block;margin-right:1rem}div.c{margin-bottom:1.5rem}</style>
<h1>Search Bot</h1>
<form id="f"><input id="q" placeholder="Holi video" required>
<select id="k"><option value="videos">Video</option><option value="images">Photo</option></select>
<button>Search</button></form><p id="s"></p><div id="out"></div>
<script>
const $=i=>document.getElementById(i);let run=0;
const el=(tag,props)=>Object.assign(document.createElement(tag),props);
const ok=u=>/^https?:/.test(u||"");
const link=(t,u)=>el("a",{textContent:t,href:u,target:"_blank",rel:"noreferrer"});
const get=async p=>{const r=await fetch("/?"+new URLSearchParams(p));if(!r.ok)throw 1;return r.json()};
function player(u){
const m=u.match(/(?:youtube\\.com\\/watch\\?v=|youtu\\.be\\/)([\\w-]{11})/),d=u.match(/dailymotion\\.com\\/video\\/(\\w+)/);
return m?"https://www.youtube.com/embed/"+m[1]:d?"https://www.dailymotion.com/embed/video/"+d[1]:""}
const frame=u=>el("iframe",{src:u,allowFullscreen:true,loading:"lazy",referrerPolicy:"strict-origin-when-cross-origin"});
function card(r,m){
const c=el("div",{className:"c"});c.append(el("p",{textContent:r.title}));
const files=m?m.files:[],players=m?m.players:[];
if(player(r.url))players.unshift(player(r.url));
const img=r.thumb||(m&&m.image);
players.slice(0,2).forEach(u=>c.append(frame(u)));
files.forEach(u=>c.append(el("video",{src:u,controls:true,preload:"metadata"}),link("Download",u)));
if(!players.length&&!files.length&&ok(img))c.append(el("img",{src:img,loading:"lazy"}));
if(ok(r.full))c.append(link("Full photo",r.full));
c.append(link("Page kholo",r.url));return c}
$("f").onsubmit=async e=>{
e.preventDefault();const id=++run;$("out").replaceChildren();$("s").textContent="Search ho raha hai…";
let list;
try{list=await get({api:"search",q:$("q").value,type:$("k").value})}catch{if(id===run)$("s").textContent="Search fail hua. Dobara try karo.";return}
if(id!==run)return;
const queue=list.filter(r=>r.visit),total=queue.length;let done=0;
list.filter(r=>!r.visit).forEach(r=>$("out").append(card(r)));
const status=()=>$("s").textContent=!list.length?"Kuch nahi mila. Dobara try karo.":done<total?"Websites check ho rahi hain: "+done+"/"+total:"Ho gaya.";
status();
await Promise.all([1,2,3,4,5,6,7,8].map(async()=>{
while(queue.length&&id===run){
const r=queue.shift();let m=null;
try{m=await get({api:"visit",url:r.url})}catch{}
if(id!==run)return;
done++;
const found=m&&(m.files.length||m.players.length);
const c=card(r,m);found?$("out").prepend(c):$("out").append(c);status()}}))};
</script>"""

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        a = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        kind = "text/html"
        if a.get("api") == "search":
            body, kind = json.dumps(search(a.get("q", "").strip(), a.get("type", "videos"))), "application/json"
        elif a.get("api") == "visit":
            body, kind = json.dumps(visit(a.get("url", ""))), "application/json"
        else:
            body = PAGE
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode("utf-8", "replace"))
