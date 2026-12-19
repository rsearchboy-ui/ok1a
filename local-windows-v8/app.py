from __future__ import annotations
import os, sys, json, sqlite3, threading, queue, time, re, shutil, subprocess, webbrowser, argparse, csv, random, ipaddress, socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode, urljoin
from urllib.request import Request, urlopen, build_opener, ProxyHandler
from urllib.error import URLError, HTTPError
from html.parser import HTMLParser

APP_DIR = Path(__file__).resolve().parent
WEB_DIR = APP_DIR / "web"
DATA_DIR = APP_DIR / "data"
DOWNLOAD_DIR = APP_DIR / "downloads"
DB_PATH = DATA_DIR / "history.sqlite3"
HOST, PORT = "127.0.0.1", 8765
MAX_BATCH = 500
DEFAULT_WORKERS = 3
RETRY_DELAYS = (5, 15, 30)


def normalize_url(url: str) -> str:
    """Normalize URLs for duplicate checks while preserving meaningful query IDs."""
    raw = (url or "").strip()
    try:
        parts = urlparse(raw)
        scheme = (parts.scheme or "https").lower()
        host = (parts.hostname or "").lower()
        if not host:
            return raw.rstrip("/")
        if host.startswith("www."):
            host = host[4:]
        port = parts.port
        netloc = host
        if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
            netloc = f"{host}:{port}"
        tracking = {"fbclid", "gclid", "dclid", "mc_cid", "mc_eid", "igshid", "si"}
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                 if k.lower() not in tracking and not k.lower().startswith("utm_")]
        query.sort(key=lambda item: (item[0].lower(), item[1]))
        path = parts.path.rstrip("/") or "/"
        return urlunparse((scheme, netloc, path, "", urlencode(query, doseq=True), ""))
    except Exception:
        return raw.rstrip("/")

class PageMetadataParser(HTMLParser):
    """Extract public page metadata and visible text without executing scripts."""
    def __init__(self):
        super().__init__(); self.meta={}; self.title=[]; self.text=[]; self.links=[]
        self._title=False; self._anchor=False; self._anchor_text=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag.lower()=="meta":
            key=(a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key and a.get("content"): self.meta[key]=a["content"].strip()
        elif tag.lower()=="title": self._title=True
        elif tag.lower()=="a": self._anchor=True; self._anchor_text=[]; self._anchor_href=a.get("href","")
    def handle_endtag(self, tag):
        if tag.lower()=="title": self._title=False
        elif tag.lower()=="a" and self._anchor:
            label=" ".join(self._anchor_text).strip()
            if label: self.links.append(label)
            self._anchor=False
    def handle_data(self, data):
        v=" ".join(data.split())
        if v:
            if self._title: self.title.append(v)
            if self._anchor: self._anchor_text.append(v)
            if len(self.text)<5000: self.text.append(v)

def safe_public_url(url):
    """Reject non-public destinations before the local inspector fetches a page."""
    parts=urlparse(url)
    if parts.scheme not in ("http","https") or not parts.hostname: return False
    try:
        ips=socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme=="https" else 80), type=socket.SOCK_STREAM)
        return bool(ips) and all(ipaddress.ip_address(x[4][0]).is_global for x in ips)
    except Exception: return False

def inspect_page_fallback(url, enable_ocr=False):
    if not safe_public_url(url): raise ValueError("Page inspection blocked: URL must resolve to a public internet host.")
    req=Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; LocalURLInspector/1.0)","Accept":"text/html,image/*;q=0.8,*/*;q=0.5"})
    with urlopen(req,timeout=15) as response:
        final_url=response.geturl(); ctype=response.headers.get("Content-Type","").lower()
        raw=response.read(3_000_000)
    if "image/" in ctype or urlparse(final_url).path.lower().endswith((".jpg",".jpeg",".png",".webp",".gif")):
        result={"url":url,"webpage_url":final_url,"available":True,"inspect_type":"image","content_type":ctype,
                "title":urlparse(final_url).path.rsplit("/",1)[-1] or "Image post","platform":urlparse(final_url).hostname or "",
                "description":"Direct image URL. Enable OCR in inspection settings to extract text from this image.","image_url":final_url,"ocr_text":"","error":""}
        if enable_ocr:
            try:
                from PIL import Image
                import pytesseract
                import io
                image_data=raw[:5_000_000]
                im=Image.open(io.BytesIO(image_data)); result["ocr_text"]=pytesseract.image_to_string(im)[:5000]
                result["ocr_status"]="OCR completed" if result["ocr_text"].strip() else "OCR completed; no readable text found"
            except Exception:
                result["ocr_status"]="OCR unavailable; install Pillow, pytesseract and the Tesseract OCR application."
        else:
            result["ocr_status"]="OCR skipped (optional setting is off)."
        return result
    if "html" not in ctype and raw[:100].lstrip().startswith(b"<") is False:
        raise ValueError("URL is not a recognized video, image or HTML page.")
    parser=PageMetadataParser(); parser.feed(raw.decode("utf-8",errors="replace"))
    m=parser.meta
    title=m.get("og:title") or m.get("twitter:title") or (" ".join(parser.title)) or "Web page"
    desc=m.get("og:description") or m.get("twitter:description") or m.get("description") or ""
    image=m.get("og:image") or m.get("twitter:image") or ""
    if image: image=urljoin(final_url,image)
    combined=(title+" "+desc+" "+" ".join(parser.links)).lower()
    page_type="ad_landing_page" if any(k in combined for k in ("shop now","buy now","learn more","sign up","get started","limited time","add to cart")) else "webpage_or_post"
    return {"url":url,"webpage_url":m.get("og:url") or final_url,"available":True,"inspect_type":page_type,
            "title":title[:500],"platform":urlparse(final_url).hostname or "","extractor":"HTML metadata",
            "description":desc[:5000],"post_text":" ".join(parser.text)[:5000],"thumbnail":image,"image_url":image,
            "canonical_url":m.get("og:url") or final_url,"site_name":m.get("og:site_name",""),
            "og_type":m.get("og:type",""),"cta_text":" | ".join(parser.links[:30]),"ocr_text":"",
            "available_extensions":[],"formats":[],"format_count":0,"error":""}

DATA_DIR.mkdir(exist_ok=True)
DOWNLOAD_DIR.mkdir(exist_ok=True)

def db():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS jobs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'video',
            quality TEXT NOT NULL DEFAULT 'best',
            status TEXT NOT NULL DEFAULT 'queued',
            progress REAL NOT NULL DEFAULT 0,
            title TEXT DEFAULT '',
            filename TEXT DEFAULT '',
            error TEXT DEFAULT '',
            speed TEXT DEFAULT '',
            eta TEXT DEFAULT '',
            downloaded TEXT DEFAULT '',
            retry_count INTEGER NOT NULL DEFAULT 0,
            browser_retry INTEGER NOT NULL DEFAULT 0,
            created REAL NOT NULL,
            updated REAL NOT NULL
        )""")
        existing = {row["name"] for row in con.execute("PRAGMA table_info(jobs)")}
        for name, decl in [("speed","TEXT DEFAULT ''"),("eta","TEXT DEFAULT ''"),
                           ("downloaded","TEXT DEFAULT ''"),("retry_count","INTEGER NOT NULL DEFAULT 0"),("browser_retry","INTEGER NOT NULL DEFAULT 0")]:
            if name not in existing:
                con.execute(f"ALTER TABLE jobs ADD COLUMN {name} {decl}")
        for name, decl in [("project_id","INTEGER NOT NULL DEFAULT 1"),("subfolder","TEXT DEFAULT ''")]:
            if name not in existing:
                con.execute(f"ALTER TABLE jobs ADD COLUMN {name} {decl}")
        con.execute("CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL UNIQUE,created REAL NOT NULL)")
        con.execute("INSERT OR IGNORE INTO projects(id,name,created) VALUES(1,'Default',?)",(time.time(),))
        con.execute("CREATE TABLE IF NOT EXISTS scheduled_batches(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,urls TEXT NOT NULL,mode TEXT NOT NULL,quality TEXT NOT NULL,subfolder TEXT DEFAULT '',run_at REAL NOT NULL,status TEXT NOT NULL DEFAULT 'scheduled',created REAL NOT NULL)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")
        # Interrupted jobs are safely returned to the queue on startup.
        con.execute("UPDATE jobs SET status='queued', error='Requeued after application restart', updated=? WHERE status='downloading'", (time.time(),))

job_queue = queue.Queue()
state_lock = threading.RLock()
workers = []
server = None
server_thread = None
transfer_controls = {}
transfer_lock = threading.RLock()
settings = {"workers": DEFAULT_WORKERS, "output": str(DOWNLOAD_DIR), "quality": "best", "retry_attempts": 3, "proxy": ""}
CONFIG_PATH = DATA_DIR / "settings.json"
try:
    if CONFIG_PATH.exists():
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(saved, dict): settings["proxy"] = str(saved.get("proxy", "")).strip()
except Exception:
    pass

def proxy_url():
    value = str(settings.get("proxy", "")).strip()
    if not value: return ""
    parts = urlparse(value)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Proxy must be a full URL such as http://127.0.0.1:8080.")
    return value

scheduler_thread = None

class TransferInterrupted(Exception):
    def __init__(self, action):
        self.action = action
        super().__init__(action)

def update_job(job_id, **fields):
    fields["updated"] = time.time()
    keys = list(fields)
    with db() as con:
        con.execute("UPDATE jobs SET " + ", ".join(k + "=?" for k in keys) + " WHERE id=?",
                    [fields[k] for k in keys] + [job_id])

def get_job(job_id):
    with db() as con:
        row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None

def enqueue_pending():
    with db() as con:
        rows = con.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY id").fetchall()
    for r in rows:
        job_queue.put(r["id"])

def progress_hook(job_id):
    def hook(d):
        with transfer_lock:
            action = transfer_controls.get(job_id)
        if action in ("pause", "cancel"):
            raise TransferInterrupted(action)
        if d.get("status") == "downloading":
            total=d.get("total_bytes") or d.get("total_bytes_estimate")
            done=d.get("downloaded_bytes",0)
            pct=round(done*100/total,1) if total else 0
            speed,eta=d.get("speed"),d.get("eta")
            update_job(job_id,status="downloading",progress=pct,
                       title=d.get("info_dict",{}).get("title","")[:300],
                       speed=(str(round(speed/1048576,2))+" MB/s" if speed else ""),
                       eta=(str(int(eta))+" sec" if eta is not None else ""),
                       downloaded=(str(round(done/1048576,1))+" MB" if done else ""))
        elif d.get("status")=="finished":
            update_job(job_id,progress=100,status="processing",filename=d.get("filename","")[:1000],speed="",eta="")
    return hook

def is_browser_auth_error(exc):
    """Only return true for errors that may be resolved by the user's logged-in browser session."""
    low=(str(exc) or exc.__class__.__name__).lower()
    markers=("private video", "this is a private video", "this video is private", "login required", "log in to", "sign in to",
             "authentication required", "cookies are missing", "cookies required", "use --cookies",
             "age-restricted", "age restricted", "confirm your age", "not a bot", "members-only",
             "members only", "only available to members", "you must be logged", "requires authentication", "requires a login")
    return any(x in low for x in markers)

def open_video_in_chrome(url):
    """Open only URLs that have already failed due to a likely authentication/session requirement."""
    candidates=[]
    if os.name == "nt":
        for env, rel in (("PROGRAMFILES", r"Google\Chrome\Application\chrome.exe"),
                         ("PROGRAMFILES(X86)", r"Google\Chrome\Application\chrome.exe"),
                         ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe")):
            base=os.environ.get(env)
            if base: candidates.append(Path(base)/rel)
    for exe in candidates:
        if exe.exists():
            subprocess.Popen([str(exe), url], close_fds=True)
            return True
    # Fallback to the system browser if Chrome is not installed in a standard location.
    return bool(webbrowser.open(url))

def classify_error(exc):
    low=(str(exc) or exc.__class__.__name__).lower()
    # Authentication/session errors are handled separately before permanent-error classification.
    permanent=("unsupported url", "video unavailable", "does not exist", "removed", "drm",
               "http error 404", "http error 410")
    if any(x in low for x in permanent): return "permanent"
    transient=("timed out", "timeout", "connection reset", "connection aborted", "temporary failure",
               "unable to download webpage", "http error 429", "http error 500", "http error 502",
               "http error 503", "http error 504", "remote end closed", "read timed out",
               "network is unreachable", "name or service not known", "failed to resolve", "getaddrinfo", "nodename nor servname")
    return "transient" if any(x in low for x in transient) else "unknown"

def run_download(job_id):
    job=get_job(job_id)
    if not job or job["status"] not in ("queued", "retrying"): return
    try:
        output=Path(settings["output"]).expanduser()
        project_id=int(job.get("project_id") or 1)
        with db() as con:
            project=con.execute("SELECT name FROM projects WHERE id=?",(project_id,)).fetchone()
        if project and project["name"]!="Default":
            safe=re.sub(r"[^A-Za-z0-9 _.-]+","_",project["name"]).strip(" .")[:60] or f"Project-{project_id}"
            output=output/safe
        subfolder=(job.get("subfolder") or "").strip().replace("\\\\","/")
        if subfolder:
            parts=[p for p in subfolder.split("/") if p not in ("", ".", "..")]
            output=output.joinpath(*parts)
        output.mkdir(parents=True, exist_ok=True)
        if not output.is_dir(): raise OSError(f"Output path is not a directory: {output}")
        probe=output / f".uvd_write_test_{os.getpid()}_{threading.get_ident()}"
        probe.write_text("ok", encoding="utf-8"); probe.unlink(missing_ok=True)
    except Exception as exc:
        update_job(job_id,status="failed",error=f"Output folder error: {exc}. Choose a writable folder in Settings.",speed="",eta="")
        return
    try: import yt_dlp
    except ImportError:
        update_job(job_id,status="failed",error=f"yt-dlp is not installed for this Python: {sys.executable}. Run install.bat, then restart.",speed="",eta="")
        return
    opts={"outtmpl":str(output / "%(id)s_%(title).80B.%(ext)s"),
          "restrictfilenames":True,"trim_file_name":100,"windowsfilenames":True, "paths":{"home":str(output)},
          "noplaylist":True,"ignoreerrors":False,"continuedl":True,"retries":5,
          "fragment_retries":5,"extractor_retries":3,"file_access_retries":3,
          "socket_timeout":45,"quiet":True,"no_warnings":True,
          "progress_hooks":[progress_hook(job_id)],"windowsfilenames":True,
          "overwrites":False,"nopart":False}
    configured_proxy = proxy_url()
    if configured_proxy:
        opts["proxy"] = configured_proxy
    if int(job.get("browser_retry", 0)):
        # yt-dlp reads the locally installed Chrome profile cookies; no cookies are exported or uploaded.
        opts["cookiesfrombrowser"]=("chrome",)
    quality,mode=job["quality"],job["mode"]
    if quality=="best": opts["format"]="bestvideo*+bestaudio/best"
    elif quality in ("1080","720","480","360"):
        opts["format"]=f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best"
    if mode in ("audio","both"):
        opts["postprocessors"]=[{"key":"FFmpegExtractAudio","preferredcodec":"mp3","preferredquality":"192"}]
        if mode=="both": opts["keepvideo"]=True
    update_job(job_id,status="downloading",error="",speed="",eta="")
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info=ydl.extract_info(job["url"],download=True)
            if info is None: raise RuntimeError("yt-dlp returned no media information; source may be unavailable or require access.")
            title=(info or {}).get("title","")
        with transfer_lock: transfer_controls.pop(job_id,None)
        update_job(job_id,status="completed",progress=100,title=title[:300],error="",speed="",eta="")
    except TransferInterrupted as exc:
        with transfer_lock: transfer_controls.pop(job_id,None)
        status="paused" if exc.action=="pause" else "cancelled"
        update_job(job_id,status=status,error="Paused by user. Resume to continue." if status=="paused" else "Cancelled by user.",speed="",eta="")
    except Exception as exc:
        with transfer_lock: action=transfer_controls.pop(job_id,None)
        if action in ("pause","cancel"):
            status="paused" if action=="pause" else "cancelled"
            update_job(job_id,status=status,error="Paused by user. Resume to continue." if status=="paused" else "Cancelled by user.",speed="",eta="")
        else:
            current=get_job(job_id) or {}
            if is_browser_auth_error(exc) and not int(current.get("browser_retry", 0)):
                # Browser fallback is deliberately selective: network/timeouts and ordinary failures never launch a browser.
                update_job(job_id,status="browser_required",speed="",eta="",
                           error="Login/session may be required. Sign in to this video in the opened Chrome window, then click 'Retry with Chrome session'. Private videos still require permission for this account.")
                try:
                    opened=open_video_in_chrome(job["url"])
                    if not opened:
                        update_job(job_id,error="Login/session may be required. Open this URL in Chrome, sign in, then click 'Retry with Chrome session'.")
                except Exception as browser_exc:
                    update_job(job_id,error=f"Browser could not be opened: {browser_exc}. Open this URL in Chrome, sign in, then click 'Retry with Chrome session'.")
                return
            if int(current.get("browser_retry", 0)) and is_browser_auth_error(exc):
                update_job(job_id,status="failed",error="Chrome-session retry was rejected. Check that Chrome is signed into an account with permission to view this video. Private videos cannot be accessed without the owner's permission.",speed="",eta="")
                return
            attempts=int(current.get("retry_count",0)); maximum=int(settings.get("retry_attempts",3))
            if classify_error(exc)!="permanent" and attempts < maximum:
                delay=RETRY_DELAYS[min(attempts,len(RETRY_DELAYS)-1)]
                update_job(job_id,status="retrying",retry_count=attempts+1,
                           error=f"Automatic retry {attempts+1}/{maximum} in {delay}s: {str(exc)[:600]}",speed="",eta="")
                time.sleep(delay)
                update_job(job_id,status="queued",error=f"Retrying ({attempts+1}/{maximum})…")
                job_queue.put(job_id)
            else: update_job(job_id,status="failed",error=str(exc)[:1500],speed="",eta="")

def worker_loop():
    while True:
        jid = job_queue.get()
        try:
            run_download(jid)
        except Exception as exc:
            update_job(jid, status="failed", error=str(exc)[:1200])
        finally:
            job_queue.task_done()

def start_workers(count=None):
    count = max(1, min(5, int(count or settings["workers"])))
    for i in range(count):
        t = threading.Thread(target=worker_loop, daemon=True, name=f"download-worker-{i+1}")
        t.start()
        workers.append(t)
    enqueue_pending()

def add_urls(urls,mode="video",quality="best",project_id=1,subfolder=""):
    urls=list(dict.fromkeys(u.strip() for u in urls if u.strip()))
    urls=[u for u in urls if re.match(r"^https?://",u,re.I)]
    if not urls: raise ValueError("No valid http/https URLs found.")
    if len(urls)>MAX_BATCH: raise ValueError(f"Maximum {MAX_BATCH} URLs per batch. Split larger lists into batches.")
    now=time.time(); ids=[]; duplicates=0
    with db() as con:
        for url in urls:
            normalized=normalize_url(url)
            prior_rows=con.execute("SELECT id,url FROM jobs WHERE project_id=?",(int(project_id or 1),)).fetchall()
            prior=next((r for r in prior_rows if normalize_url(r["url"])==normalized),None)
            if prior: duplicates+=1; continue
            cur=con.execute("INSERT INTO jobs(url,mode,quality,status,created,updated,project_id,subfolder) VALUES(?,?,?,'queued',?,?,?,?)",(url,mode,quality,now,now,int(project_id or 1),str(subfolder or "")))
            ids.append(cur.lastrowid)
    for jid in ids: job_queue.put(jid)
    add_urls.last_duplicates=duplicates
    return ids
add_urls.last_duplicates=0

def read_json(handler):
    n = int(handler.headers.get("Content-Length", "0"))
    if n > 5_000_000:
        raise ValueError("Request too large.")
    return json.loads(handler.rfile.read(n) or b"{}")

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)
    def log_message(self, fmt, *args):
        pass
    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/tiktok-check":
            hosts = ["www.tiktok.com", "vm.tiktok.com", "www.tiktokcdn.com"]
            configured = proxy_url()
            profiles = [{"name": "Direct", "proxy": ""}]
            if configured: profiles.append({"name": "Configured proxy", "proxy": configured})
            checks = []
            for profile in profiles:
                for host in hosts:
                    item = {"profile": profile["name"], "host": host, "dns": False, "https": False, "detail": ""}
                    try:
                        if not profile["proxy"]:
                            socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
                            item["dns"] = True
                        else:
                            item["dns"] = True  # Proxy resolves the destination host remotely.
                        req = Request("https://" + host + "/", headers={"User-Agent": "Mozilla/5.0"}, method="HEAD")
                        opener = build_opener(ProxyHandler({"http": profile["proxy"], "https": profile["proxy"]})) if profile["proxy"] else build_opener()
                        try:
                            with opener.open(req, timeout=10) as response:
                                item["https"] = True; item["detail"] = f"HTTP {response.status}"
                        except HTTPError as exc:
                            item["https"] = True; item["detail"] = f"HTTP {exc.code} (host responded)"
                        except Exception as exc:
                            item["detail"] = str(exc)[:220]
                    except Exception as exc:
                        item["detail"] = str(exc)[:220]
                    checks.append(item)
            try:
                import yt_dlp
                version = getattr(yt_dlp.version, "__version__", "unknown")
            except Exception:
                version = "not installed"
            direct_ok = any(x["https"] for x in checks if x["profile"] == "Direct")
            proxy_ok = any(x["https"] for x in checks if x["profile"] == "Configured proxy")
            summary = ("Direct connection can reach at least one TikTok host." if direct_ok else "Direct connection could not reach any tested TikTok host.")
            if configured: summary += (" Configured proxy can reach at least one tested host." if proxy_ok else " Configured proxy also failed; verify the proxy address, credentials, and provider rules.")
            else: summary += " No proxy is configured; add one below to compare routes."
            self.send_json({"checks": checks, "yt_dlp": version, "network_summary": summary, "proxy_configured": bool(configured)})
        if path == "/api/cache/status":
            candidates=[]
            appdata=os.environ.get("APPDATA")
            if appdata: candidates.append(Path(appdata)/"yt-dlp"/"cache")
            candidates.append(Path.home()/".cache"/"yt-dlp")
            found=[p for p in candidates if p.exists()]
            total=0
            for root in found:
                for item in root.rglob("*"):
                    if item.is_file():
                        try: total+=item.stat().st_size
                        except OSError: pass
            self.send_json({"locations":[str(p) for p in found],"bytes":total,"exists":bool(found)})
        elif path == "/api/health":
            try:
                import yt_dlp
                ytdlp_info = {"installed": True, "version": getattr(yt_dlp.version, "__version__", "unknown")}
            except Exception as exc:
                ytdlp_info = {"installed": False, "error": str(exc)}
            self.send_json({"ok": True, "python": sys.version.split()[0], "yt_dlp": ytdlp_info,
                            "max_batch": MAX_BATCH})
        elif path == "/api/status":
            with db() as con:
                rows = con.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 1000").fetchall()
                counts = {r["status"]: r["n"] for r in con.execute("SELECT status,COUNT(*) n FROM jobs GROUP BY status")}
                projects=[dict(r) for r in con.execute("SELECT * FROM projects ORDER BY id")]
                schedules=[dict(r) for r in con.execute("SELECT id,project_id,run_at,status,mode,quality,subfolder FROM scheduled_batches ORDER BY run_at")]
            self.send_json({"jobs":[dict(r) for r in rows], "counts":counts,
                            "settings":settings, "queue_size":job_queue.qsize(),
                            "projects":projects,"schedules":schedules})
        elif path == "/api/incomplete.txt":
            with db() as con:
                rows=con.execute("SELECT url FROM jobs WHERE status IN ('failed','cancelled','paused','browser_required','queued','downloading','processing') ORDER BY id").fetchall()
            body="\r\n".join(dict.fromkeys(r["url"] for r in rows))+"\r\n"
            data=body.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type","text/plain; charset=utf-8")
            self.send_header("Content-Disposition",'attachment; filename="incomplete-urls.txt"')
            self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
        elif path == "/api/health":
            self.send_json({"ok":True,"max_batch":MAX_BATCH})
        else:
            return super().do_GET()
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = read_json(self)
            if path == "/api/tiktok-inspect":
                url = str(data.get("url", "")).strip()
                parts = urlparse(url)
                if parts.scheme not in ("http", "https") or not parts.hostname or not (parts.hostname == "tiktok.com" or parts.hostname.endswith(".tiktok.com")):
                    return self.send_json({"error": "Enter a valid public TikTok URL."}, 400)
                try:
                    import yt_dlp
                    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True, "socket_timeout": 15, "retries": 1, "extractor_retries": 1}
                    configured_proxy = proxy_url()
                    if configured_proxy: opts["proxy"] = configured_proxy
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=False)
                    self.send_json({"ok": True, "title": (info or {}).get("title", ""), "extractor": (info or {}).get("extractor", ""), "duration": (info or {}).get("duration"), "formats": len((info or {}).get("formats") or []), "message": "TikTok URL inspection succeeded. You can now queue this URL for download."})
                except Exception as exc:
                    low = str(exc).lower()
                    category = "network_or_isp_block" if any(x in low for x in ("timed out", "connection refused", "connection reset", "name or service not known", "failed to resolve", "network is unreachable", "urlopen error")) else "extractor_or_access_error"
                    self.send_json({"ok": False, "category": category, "error": str(exc)[:1200], "message": "The URL could not be inspected. Check the network diagnosis below; this tool does not bypass ISP restrictions or access controls."}, 200)
            elif path == "/api/add":
                raw = data.get("urls", [])
                if isinstance(raw, str): raw = raw.splitlines()
                ids = add_urls(raw, data.get("mode","video"), data.get("quality","best"),
                               data.get("project_id",1), data.get("subfolder",""))
                self.send_json({"ok":True,"ids":ids,"added":len(ids),"duplicates":add_urls.last_duplicates})
            elif path == "/api/projects":
                name=str(data.get("name","")).strip()
                if not name: return self.send_json({"error":"Enter a project name."},400)
                with db() as con:
                    cur=con.execute("INSERT INTO projects(name,created) VALUES(?,?)",(name[:80],time.time()))
                    pid=cur.lastrowid
                self.send_json({"ok":True,"id":pid,"name":name[:80]})
            elif path == "/api/schedule":
                raw=data.get("urls",[])
                if isinstance(raw,str): raw=raw.splitlines()
                urls=list(dict.fromkeys(u.strip() for u in raw if re.match(r"^https?://",u.strip(),re.I)))
                if not urls: return self.send_json({"error":"Add at least one valid URL to schedule."},400)
                if len(urls)>MAX_BATCH: return self.send_json({"error":f"Maximum {MAX_BATCH} URLs per scheduled batch."},400)
                run_at=float(data.get("run_at",0))
                if run_at<=time.time(): return self.send_json({"error":"Schedule time must be in the future."},400)
                with db() as con:
                    cur=con.execute("INSERT INTO scheduled_batches(project_id,urls,mode,quality,subfolder,run_at,status,created) VALUES(?,?,?,?,?,?,'scheduled',?)",
                        (int(data.get("project_id",1)),json.dumps(urls),data.get("mode","video"),data.get("quality","best"),str(data.get("subfolder","")),run_at,time.time()))
                self.send_json({"ok":True,"id":cur.lastrowid,"scheduled":len(urls)})
            elif path == "/api/cache/clear":
                candidates=[]
                appdata=os.environ.get("APPDATA")
                if appdata: candidates.append(Path(appdata)/"yt-dlp"/"cache")
                candidates.append(Path.home()/".cache"/"yt-dlp")
                removed=0
                for cache_path in candidates:
                    if cache_path.exists():
                        shutil.rmtree(cache_path,ignore_errors=False); removed+=1
                self.send_json({"ok":True,"cleared_locations":removed,"message":"yt-dlp cache cleared. Partial downloads and job history were preserved."})
            elif path == "/api/preview":
                raw = data.get("urls", [])
                if isinstance(raw, str):
                    raw = raw.splitlines()
                urls = list(dict.fromkeys(u.strip() for u in raw if u.strip()))
                urls = [u for u in urls if re.match(r"^https?://", u, re.I)]
                if not urls:
                    return self.send_json({"error":"Paste at least one valid http:// or https:// URL."},400)
                if len(urls) > MAX_BATCH:
                    return self.send_json({"error":f"Maximum {MAX_BATCH} URLs per preview."},400)
                try:
                    import yt_dlp
                except ImportError:
                    return self.send_json({"error":"yt-dlp is missing from this Python installation. Run install.bat or Update-yt-dlp.bat, then restart the app."},500)

                enable_ocr = bool(data.get("enable_ocr", False))
                def inspect_one(url):
                    preview_opts = {
                        "quiet": True, "no_warnings": True, "skip_download": True,
                        "noplaylist": True, "extract_flat": False,
                        "socket_timeout": 20, "retries": 1, "extractor_retries": 1,
                    }
                    try:
                        with yt_dlp.YoutubeDL(preview_opts) as ydl:
                            info = ydl.extract_info(url, download=False)
                        if not info:
                            raise ValueError("The extractor returned no metadata.")
                        formats = info.get("formats") or []
                        playable = [f for f in formats if f.get("url") and f.get("vcodec") not in (None, "none")]
                        playable.sort(key=lambda f: (int(f.get("height") or 0), int(f.get("tbr") or 0),
                                                     1 if f.get("ext") == "mp4" else 0), reverse=True)
                        # Prefer a progressive stream containing both video and audio for in-app playback.
                        browser_playable = [f for f in playable if str(f.get("url") or "").startswith(("http://", "https://"))]
                        browser_playable.sort(key=lambda f: (
                            1 if f.get("acodec") not in (None, "none") else 0,
                            1 if str(f.get("ext") or "").lower() in ("mp4", "webm", "ogg", "m4v", "mov") else 0,
                            int(f.get("height") or 0), int(f.get("tbr") or 0)
                        ), reverse=True)
                        browser_best = browser_playable[0] if browser_playable else {}
                        best = playable[0] if playable else {}
                        all_url_formats = [f for f in formats if f.get("url")]
                        all_url_formats.sort(key=lambda f: (int(f.get("height") or 0), int(f.get("tbr") or 0),
                                                            1 if f.get("ext") == "mp4" else 0), reverse=True)
                        def first_value(*values):
                            return next((v for v in values if v not in (None, "")), "")
                        def fmt_size(value):
                            try: return int(value)
                            except (TypeError, ValueError): return None
                        ext_values = sorted({str(f.get("ext")) for f in formats if f.get("ext")})
                        format_rows = []
                        for f in all_url_formats[:30]:
                            format_rows.append({
                                "format_id": str(f.get("format_id") or ""),
                                "format_type": ("video+audio" if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")
                                                else "video" if f.get("vcodec") not in (None, "none") else "audio"),
                                "ext": str(f.get("ext") or ""),
                                "resolution": str(f.get("resolution") or
                                    (f"{f.get('width')}x{f.get('height')}" if f.get("width") and f.get("height") else f.get("format_note") or "")),
                                "width": f.get("width"), "height": f.get("height"),
                                "fps": f.get("fps"), "tbr": f.get("tbr"),
                                "filesize": fmt_size(f.get("filesize") or f.get("filesize_approx")),
                                "vcodec": str(f.get("vcodec") or ""),
                                "acodec": str(f.get("acodec") or ""),
                                "protocol": str(f.get("protocol") or ""),
                                "format_note": str(f.get("format_note") or "")
                            })
                        return {
                            "url": url, "webpage_url": str(info.get("webpage_url") or url),
                            "available": True, "availability": str(info.get("availability") or "unknown"),
                            "title": str(info.get("title") or "Untitled"),
                            "thumbnail": str(info.get("thumbnail") or ""),
                            "duration": info.get("duration"), "duration_seconds": info.get("duration"),
                            "uploader": str(info.get("uploader") or info.get("channel") or ""),
                            "uploader_id": str(info.get("uploader_id") or info.get("channel_id") or ""),
                            "uploader_url": str(info.get("uploader_url") or info.get("channel_url") or ""),
                            "platform": str(info.get("extractor_key") or info.get("extractor") or "Unknown"),
                            "extractor": str(info.get("extractor") or ""),
                            "id": str(info.get("id") or ""),
                            "description": str(info.get("description") or "")[:2500],
                            "upload_date": str(info.get("upload_date") or ""),
                            "release_timestamp": info.get("release_timestamp"),
                            "timestamp": info.get("timestamp"),
                            "view_count": info.get("view_count"), "views": info.get("view_count"),
                            "like_count": info.get("like_count"), "likes": info.get("like_count"),
                            "comment_count": info.get("comment_count"), "comments": info.get("comment_count"),
                            "repost_count": info.get("repost_count"),
                            "tags": info.get("tags") or [], "categories": info.get("categories") or [],
                            "language": str(info.get("language") or ""),
                            "live_status": str(info.get("live_status") or ""),
                            "age_limit": info.get("age_limit"),
                            "width": first_value(best.get("width"), info.get("width")),
                            "height": first_value(best.get("height"), info.get("height")),
                            "resolution": str(first_value(best.get("resolution"),
                                f"{best.get('width')}x{best.get('height')}" if best.get("width") and best.get("height") else info.get("resolution"))),
                            "aspect_ratio": first_value(best.get("aspect_ratio"), info.get("aspect_ratio")),
                            "fps": first_value(best.get("fps"), info.get("fps")),
                            "dynamic_range": str(first_value(best.get("dynamic_range"), info.get("dynamic_range"))),
                            "file_extension": str(first_value(best.get("ext"), info.get("ext"))),
                            "ext": str(first_value(best.get("ext"), info.get("ext"))),
                            "format_id": str(first_value(best.get("format_id"), info.get("format_id"))),
                            "format_note": str(first_value(best.get("format_note"), info.get("format_note"))),
                            "protocol": str(first_value(best.get("protocol"), info.get("protocol"))),
                            "vcodec": str(first_value(best.get("vcodec"), info.get("vcodec"))),
                            "acodec": str(first_value(best.get("acodec"), info.get("acodec"))),
                            "audio_channels": first_value(best.get("audio_channels"), info.get("audio_channels")),
                            "filesize": fmt_size(best.get("filesize") or info.get("filesize")),
                            "filesize_approx": fmt_size(best.get("filesize_approx") or info.get("filesize_approx")),
                            "available_extensions": ext_values, "format_count": len(formats),
                            "formats": format_rows,
                            "preview_media_url": str(browser_best.get("url") or ""),
                            "preview_media_ext": str(browser_best.get("ext") or ""),
                            "preview_media_has_audio": bool(browser_best and browser_best.get("acodec") not in (None, "none")),
                            "error": ""
                        }
                    except Exception as exc:
                        # Non-video fallback: inspect image files and ordinary/ad landing pages.
                        try:
                            return inspect_page_fallback(url, enable_ocr=enable_ocr)
                        except Exception as page_exc:
                            return {"url":url,"available":False,"inspect_type":"unknown",
                                    "title":"Could not inspect this URL",
                                    "error":(str(page_exc).strip() or exc.__class__.__name__)[:700]}

                results = [None] * len(urls)
                with ThreadPoolExecutor(max_workers=min(4, len(urls))) as pool:
                    futures = {pool.submit(inspect_one, url): i for i, url in enumerate(urls)}
                    for future in as_completed(futures):
                        results[futures[future]] = future.result()
                self.send_json({"results": results, "checked": len(results),
                                "available": sum(1 for x in results if x and x.get("available"))})
            elif path == "/api/action":
                action=data.get("action"); jid=int(data.get("id",0))
                if action=="stop_all":
                    with db() as con:
                        rows=con.execute("SELECT id,status FROM jobs WHERE status IN ('queued','downloading','retrying')").fetchall()
                        con.execute("UPDATE jobs SET status='paused',error='Paused by user (Stop all).',updated=? WHERE status IN ('queued','retrying')",(time.time(),))
                    with transfer_lock:
                        for row in rows:
                            if row["status"]=="downloading": transfer_controls[row["id"]]="pause"
                    return self.send_json({"ok":True,"paused":len(rows)})
                if action=="resume_all":
                    with db() as con:
                        rows=con.execute("SELECT id FROM jobs WHERE status='paused' ORDER BY id").fetchall()
                        ids=[r["id"] for r in rows]
                        con.execute("UPDATE jobs SET status='queued',error='',updated=? WHERE status='paused'",(time.time(),))
                    for item_id in ids: job_queue.put(item_id)
                    return self.send_json({"ok":True,"resumed":len(ids)})
                if action=="remove_duplicates":
                    removed=0
                    with db() as con:
                        rows=con.execute("SELECT id,url,status FROM jobs ORDER BY id ASC").fetchall()
                        seen=set()
                        for row in rows:
                            key=normalize_url(row["url"])
                            if key in seen and row["status"] not in ("downloading","processing"):
                                con.execute("DELETE FROM jobs WHERE id=?",(row["id"],)); removed+=1
                            else:
                                seen.add(key)
                    return self.send_json({"ok":True,"removed":removed})
                if action=="clear_previous":
                    # Keep active work and queued jobs; clear only finished/failed history.
                    with db() as con:
                        cur=con.execute("DELETE FROM jobs WHERE status IN ('completed','failed','cancelled','paused','browser_required')")
                    return self.send_json({"ok":True,"removed":cur.rowcount})
                if action=="clear_completed":
                    with db() as con: con.execute("DELETE FROM jobs WHERE status IN ('completed','cancelled')")
                    return self.send_json({"ok":True})
                if action == "retry_selected":
                    ids=[int(x) for x in data.get("ids",[]) if str(x).isdigit()]
                    retried=[]
                    for item_id in ids:
                        job=get_job(item_id)
                        if job and job["status"] in ("failed","cancelled","browser_required","paused"):
                            update_job(item_id,status="queued",progress=0,error="",retry_count=0,browser_retry=0)
                            retried.append(item_id)
                    for item_id in retried: job_queue.put(item_id)
                    return self.send_json({"ok":True,"retried":len(retried)})
                if action in ("retry_failed", "retry_incomplete"):
                    statuses=("failed",) if action=="retry_failed" else ("failed", "cancelled")
                    marks=",".join("?" for _ in statuses)
                    with db() as con:
                        rows=con.execute(f"SELECT id FROM jobs WHERE status IN ({marks}) ORDER BY id",statuses).fetchall()
                        ids=[r["id"] for r in rows]
                        for item_id in ids:
                            con.execute("UPDATE jobs SET status='queued',progress=0,error='',retry_count=0,updated=? WHERE id=?",(time.time(),item_id))
                    for item_id in ids: job_queue.put(item_id)
                    return self.send_json({"ok":True,"retried":len(ids)})
                job=get_job(jid)
                if not job: return self.send_json({"error":"Job not found"},404)
                if action=="retry":
                    update_job(jid,status="queued",progress=0,error="",retry_count=0,browser_retry=0); job_queue.put(jid)
                elif action=="open_browser":
                    if not job.get("url"): return self.send_json({"error":"Job has no URL."},400)
                    opened=open_video_in_chrome(job["url"])
                    return self.send_json({"ok":opened,"message":"Opened in browser." if opened else "Could not launch browser."})
                elif action=="retry_browser":
                    if job["status"]!="browser_required": return self.send_json({"error":"This job is not waiting for browser authentication."},400)
                    update_job(jid,status="queued",progress=0,error="Retrying with the local Chrome session…",retry_count=0,browser_retry=1)
                    job_queue.put(jid)
                elif action=="pause":
                    if job["status"]=="queued": update_job(jid,status="paused",error="Paused by user.")
                    elif job["status"]=="downloading":
                        with transfer_lock: transfer_controls[jid]="pause"
                    else: return self.send_json({"error":"Only queued or active jobs can be paused."},400)
                elif action=="resume":
                    if job["status"]!="paused": return self.send_json({"error":"Only paused jobs can be resumed."},400)
                    update_job(jid,status="queued",error="",speed="",eta=""); job_queue.put(jid)
                elif action=="cancel":
                    if job["status"]=="downloading":
                        with transfer_lock: transfer_controls[jid]="cancel"
                    else: update_job(jid,status="cancelled",error="Cancelled by user.")
                elif action=="delete":
                    if job["status"]=="downloading":
                        with transfer_lock: transfer_controls[jid]="cancel"
                    with db() as con: con.execute("DELETE FROM jobs WHERE id=?",(jid,))
                else: return self.send_json({"error":"Unknown action"},400)
                self.send_json({"ok":True})
            elif path == "/api/settings":
                out = data.get("output", settings["output"])
                p = Path(out).expanduser()
                p.mkdir(parents=True, exist_ok=True)
                settings["output"] = str(p.resolve())
                settings["workers"] = max(1,min(5,int(data.get("workers",settings["workers"]))))
                candidate_proxy = str(data.get("proxy", settings.get("proxy", ""))).strip()
                if candidate_proxy:
                    parts = urlparse(candidate_proxy)
                    if parts.scheme not in ("http", "https") or not parts.hostname:
                        return self.send_json({"error":"Proxy must be a full URL, e.g. http://127.0.0.1:8080."},400)
                settings["proxy"] = candidate_proxy
                CONFIG_PATH.parent.mkdir(exist_ok=True)
                CONFIG_PATH.write_text(json.dumps({"proxy": candidate_proxy}, indent=2), encoding="utf-8")
                if len(workers) < settings["workers"]:
                    start_workers(settings["workers"] - len(workers))
                self.send_json({"ok":True,"settings":settings})
            else:
                self.send_json({"error":"Not found"},404)
        except Exception as exc:
            self.send_json({"error":str(exc)},400)

def scheduler_loop():
    while True:
        try:
            now=time.time()
            with db() as con:
                rows=[dict(r) for r in con.execute("SELECT * FROM scheduled_batches WHERE status='scheduled' AND run_at<=? ORDER BY run_at",(now,)).fetchall()]
            for row in rows:
                with db() as con:
                    cur=con.execute("UPDATE scheduled_batches SET status='running' WHERE id=? AND status='scheduled'",(row["id"],))
                    if cur.rowcount==0: continue
                try:
                    add_urls(json.loads(row["urls"]),row["mode"],row["quality"],row["project_id"],row["subfolder"])
                    final_status="completed"
                except Exception:
                    final_status="failed"
                with db() as con:
                    con.execute("UPDATE scheduled_batches SET status=? WHERE id=?",(final_status,row["id"]))
        except Exception:
            pass
        time.sleep(2)

def start_scheduler():
    global scheduler_thread
    if scheduler_thread and scheduler_thread.is_alive(): return
    scheduler_thread=threading.Thread(target=scheduler_loop,daemon=True,name="batch-scheduler")
    scheduler_thread.start()

def start_server():
    global server, server_thread
    if server: return
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

def open_browser():
    start_server()
    webbrowser.open(f"http://{HOST}:{PORT}/index.html")

def desktop_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    start_server()
    root = tk.Tk()
    root.title("Universal Bulk Video Downloader")
    root.geometry("1040x700")
    root.minsize(850,560)
    style = ttk.Style()
    try: style.theme_use("clam")
    except: pass
    top = ttk.Frame(root, padding=12); top.pack(fill="x")
    ttk.Label(top,text="UNIVERSAL BULK VIDEO DOWNLOADER",font=("Segoe UI",16,"bold")).pack(side="left")
    ttk.Button(top,text="Open Browser Dashboard",command=lambda:webbrowser.open(f"http://{HOST}:{PORT}/index.html")).pack(side="right")
    panel = ttk.LabelFrame(root,text="Add URLs",padding=10); panel.pack(fill="x",padx=12,pady=6)
    txt = tk.Text(panel,height=6,wrap="none"); txt.pack(fill="x")
    controls=ttk.Frame(panel); controls.pack(fill="x",pady=7)
    mode=tk.StringVar(value="video"); quality=tk.StringVar(value="best")
    ttk.Label(controls,text="Mode").pack(side="left")
    ttk.Combobox(controls,textvariable=mode,values=["video","audio","both"],width=10,state="readonly").pack(side="left",padx=5)
    ttk.Label(controls,text="Quality").pack(side="left",padx=(12,0))
    ttk.Combobox(controls,textvariable=quality,values=["best","1080","720","480","360"],width=10,state="readonly").pack(side="left",padx=5)
    def add_text():
        try:
            ids=add_urls(txt.get("1.0","end").splitlines(),mode.get(),quality.get())
            txt.delete("1.0","end")
            messagebox.showinfo("Added",f"Added {len(ids)} URLs to the queue.")
        except Exception as e: messagebox.showerror("Cannot add URLs",str(e))
    def import_file():
        f=filedialog.askopenfilename(filetypes=[("URL lists","*.txt *.csv"),("All files","*.*")])
        if not f:return
        try:
            if f.lower().endswith(".csv"):
                with open(f,encoding="utf-8-sig",newline="") as h:
                    rows=list(csv.reader(h))
                lines=[c for row in rows for c in row if c.strip().lower().startswith(("http://","https://"))]
            else: lines=Path(f).read_text(encoding="utf-8-sig").splitlines()
            txt.insert("end","\n".join(lines)+"\n")
        except Exception as e: messagebox.showerror("Import error",str(e))
    ttk.Button(controls,text="Import TXT/CSV",command=import_file).pack(side="left",padx=8)
    ttk.Button(controls,text="Add to Queue",command=add_text).pack(side="right")
    stats=ttk.Frame(root,padding=(12,5));stats.pack(fill="x")
    stat_label=ttk.Label(stats,text="Queued: 0 | Downloading: 0 | Completed: 0 | Failed: 0")
    stat_label.pack(side="left")
    ttk.Button(stats,text="Refresh",command=lambda:refresh()).pack(side="right")
    cols=("id","status","progress","title","url","error")
    tree=ttk.Treeview(root,columns=cols,show="headings",height=16)
    widths={"id":55,"status":100,"progress":80,"title":180,"url":280,"error":220}
    for c in cols:
        tree.heading(c,text=c.title());tree.column(c,width=widths[c],stretch=(c in ("title","url","error")))
    tree.pack(fill="both",expand=True,padx=12,pady=5)
    bottom=ttk.Frame(root,padding=8);bottom.pack(fill="x")
    actions1=ttk.Frame(bottom);actions1.pack(fill="x",pady=2)
    actions2=ttk.Frame(bottom);actions2.pack(fill="x",pady=2)
    def selected():
        s=tree.selection()
        return int(tree.item(s[0],"values")[0]) if s else None
    def act(a):
        jid=selected()
        if not jid: messagebox.showinfo("Select a job","Select a row first.");return
        try:
            req=Request(f"http://{HOST}:{PORT}/api/action",data=json.dumps({"action":a,"id":jid}).encode(),headers={"Content-Type":"application/json"})
            urlopen(req,timeout=5).read();refresh()
        except Exception as e:messagebox.showerror("Action failed",str(e))
    ttk.Button(actions1,text="Retry Selected",command=lambda:act("retry")).pack(side="left",padx=3)
    def bulk_action(a):
        try:
            req=Request(f"http://{HOST}:{PORT}/api/action",data=json.dumps({"action":a,"id":0}).encode(),headers={"Content-Type":"application/json"})
            result=json.loads(urlopen(req,timeout=10).read())
            messagebox.showinfo("Retry queue",f"Queued {result.get('retried',0)} job(s).")
            refresh()
        except Exception as e: messagebox.showerror("Retry failed",str(e))
    ttk.Button(actions1,text="Retry ALL Failed",command=lambda:bulk_action("retry_failed")).pack(side="left",padx=3)
    ttk.Button(actions1,text="Retry Failed + Cancelled",command=lambda:bulk_action("retry_incomplete")).pack(side="left",padx=3)
    ttk.Button(actions1,text="Open Selected in Chrome",command=lambda:act("open_browser")).pack(side="left",padx=3)
    ttk.Button(actions1,text="Retry with Chrome Session",command=lambda:act("retry_browser")).pack(side="left",padx=3)
    ttk.Button(actions2,text="Pause Selected",command=lambda:act("pause")).pack(side="left",padx=3)
    ttk.Button(actions2,text="Resume Selected",command=lambda:act("resume")).pack(side="left",padx=3)
    ttk.Button(actions2,text="Cancel Selected",command=lambda:act("cancel")).pack(side="left",padx=3)
    ttk.Button(actions2,text="Delete Selected",command=lambda:act("delete")).pack(side="left",padx=3)
    ttk.Button(actions2,text="Open Downloads Folder",command=lambda:os.startfile(str(DOWNLOAD_DIR))).pack(side="right",padx=3)
    def refresh():
        try:
            data=json.loads(urlopen(f"http://{HOST}:{PORT}/api/status",timeout=3).read())
            counts=data["counts"]
            stat_label.config(text=" | ".join(f"{k.title()}: {counts.get(k,0)}" for k in ["queued","retrying","downloading","browser_required","completed","failed"]))
            selected_ids=set()
            for item in tree.selection():
                vals=tree.item(item,"values")
                if vals: selected_ids.add(str(vals[0]))
            for item in tree.get_children():tree.delete(item)
            new_selection=[]
            for j in reversed(data["jobs"]):
                item=tree.insert("","end",values=(j["id"],j["status"],f'{j["progress"]:.1f}%',j["title"],j["url"],j["error"]))
                if str(j["id"]) in selected_ids: new_selection.append(item)
            if new_selection: tree.selection_set(new_selection)
        except:pass
    def tick():
        refresh();root.after(1800,tick)
    tick()
    root.mainloop()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser",action="store_true",help="Start browser interface")
    parser.add_argument("--desktop",action="store_true",help="Start desktop interface")
    args=parser.parse_args()
    init_db()
    start_scheduler()
    start_workers()
    if args.browser:
        start_server()
        webbrowser.open(f"http://{HOST}:{PORT}/index.html")
        print(f"Browser dashboard running at http://{HOST}:{PORT}/index.html")
        try:
            while True: time.sleep(1)
        except KeyboardInterrupt:
            server.shutdown()
    else:
        desktop_gui()

if __name__=="__main__":
    main()
