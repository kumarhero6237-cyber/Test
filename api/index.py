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

WORDS = ["video", "video download", "hd video", "status video", "free stock video", "video clips",
         "video song", "footage", "new video", "short video", "mp4", "full video", "whatsapp status",
         "celebration video", "festival video"]
ROUNDS = len(WORDS) * 3  # har shabd ke 3 pages

def search(q, kind, n):
    """Ek round = chhota batch, taaki timeout aur block kam ho."""
    if kind == "images":
        jobs = [("images", q, n + 1)]
    else:
        page, w = divmod(n, len(WORDS))
        jobs = [("text", q + " " + WORDS[w], page + 1)]
        if n < 5:
            jobs.append(("videos", q, n + 1))
    out = []
    for method, found in map(run, jobs):
        for x in found:
            url = x.get("content") or x.get("href") or x.get("url")
            if not web(url) or "wikipedia.org" in url:
                continue
            thumbs = x.get("images") or {}
            out.append({"url": url, "title": x.get("title") or url, "full": x.get("image", ""),
                        "thumb": x.get("thumbnail") or thumbs.get("medium", ""),
                        "visit": method == "text"})
    return {"items": out, "last": n + 1 >= (10 if kind == "images" else ROUNDS)}

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Search Bot</title>
<style>body{font:16px system-ui;max-width:40rem;margin:auto;padding:1rem}
img,video,iframe{width:100%;border:0;border-radius:8px}iframe{aspect-ratio:16/9}
input,select,button{font:inherit;padding:.5rem}a{display:inline-block;margin-right:1rem}div.c{margin-bottom:1.5rem}</style>
<h1>Search Bot</h1>
<form id="f"><input id="q" placeholder="Holi video" required>
<select id="k"><option value="videos">Video</option><option value="images">Photo</option></select>
<button>Search</button> <button type="button" id="stop">Stop</button></form><p id="s"></p><div id="out"></div>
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
const wait=ms=>new Promise(r=>setTimeout(r,ms));
$("stop").onclick=()=>{run++;$("s").textContent+=" (roka gaya)"};
$("f").onsubmit=async e=>{
e.preventDefault();const id=++run,q=$("q").value,type=$("k").value;
$("out").replaceChildren();
const seen=new Set(),sites={},queue=[];
let round=0,empty=0,total=0,sitesDone=0,searching=true;
const status=t=>$("s").textContent=(t||(searching?"Search jaari hai":"Ho gaya"))+" — "+total+" results, "+sitesDone+" websites check";
const worker=async()=>{
while(id===run&&(searching||queue.length)){
const r=queue.shift();if(!r){await wait(500);continue}
let m=null;try{m=await get({api:"visit",url:r.url})}catch{}
if(id!==run)return;
sitesDone++;total++;
const c=card(r,m);m&&(m.files.length||m.players.length)?$("out").prepend(c):$("out").append(c);status()}};
const workers=[1,2,3,4,5,6].map(worker);
status();
while(id===run&&searching){
if(queue.length>20){await wait(1000);continue}
let data=null;try{data=await get({api:"search",q,type,round})}catch{}
if(id!==run)return;
let fresh=0;
for(const r of data?data.items:[]){
const key=type==="images"?r.full:r.url;
if(!key||seen.has(key))continue;
seen.add(key);
if(r.visit){const h=new URL(r.url).hostname;sites[h]=(sites[h]||0)+1;if(sites[h]>5)continue;queue.push(r)}
else{$("out").append(card(r));total++}
fresh++}
empty=fresh?0:empty+1;round++;
if((data&&data.last)||empty>=8)searching=false;
status();
if(searching)await wait(fresh?800:3000)}
searching=false;await Promise.all(workers);
if(id===run)status(total?"Ho gaya":"Kuch nahi mila")};
</script>"""

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        a = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        kind = "text/html"
        if a.get("api") == "search":
            body, kind = json.dumps(search(a.get("q", "").strip(), a.get("type", "videos"), int(a["round"]) if a.get("round", "").isdigit() else 0)), "application/json"
        elif a.get("api") == "visit":
            body, kind = json.dumps(visit(a.get("url", ""))), "application/json"
        else:
            body = PAGE
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode("utf-8", "replace"))
