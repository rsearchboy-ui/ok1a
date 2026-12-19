from __future__ import annotations
import ipaddress, os, re, socket, tempfile, shutil
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.background import BackgroundTask

app = FastAPI(title="Universal Video Downloader Vercel API", version="10.6.0")
# Temporary per-invocation file ceiling. The response is streamed, avoiding
# Vercel's non-streamed 4.5 MB response-body ceiling. Runtime remains limited.
MAX_FILE_BYTES = 512 * 1024 * 1024
MAX_FUNCTION_SECONDS = 300


def validate_public_url(url: str) -> str:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise HTTPException(400, "Enter a valid http(s) URL.")
    host = p.hostname.lower().rstrip(".")
    if host in {"localhost"} or host.endswith(".localhost"):
        raise HTTPException(400, "Localhost URLs are not allowed.")
    try:
        infos = socket.getaddrinfo(host, p.port or (443 if p.scheme == "https" else 80), type=socket.SOCK_STREAM)
        if not infos:
            raise ValueError("No DNS results")
        for item in infos:
            ip = ipaddress.ip_address(item[4][0])
            if not ip.is_global:
                raise ValueError("Non-public destination")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "URL host could not be verified as a public internet destination.")
    return url


def ydl_options():
    return {"quiet": True, "no_warnings": True, "noplaylist": True,
            "socket_timeout": 20, "retries": 1, "extractor_retries": 1,
            "fragment_retries": 1, "no_color": True}


@app.get("/health")
@app.get("/api/health")
def health():
    try:
        import yt_dlp
        ytdlp = getattr(yt_dlp.version, "__version__", "unknown")
    except Exception:
        ytdlp = "not installed"
    return {"ok": True, "app_version": "10.6.0", "edition": "Vercel serverless",
            "yt_dlp": ytdlp, "max_file_mb": MAX_FILE_BYTES // (1024 * 1024),
            "max_function_seconds": MAX_FUNCTION_SECONDS, "download_delivery": "streamed response",
            "permanent_video_storage": False,
            "browser_provider_configured": bool(os.environ.get("BROWSERBASE_API_KEY")),
            "tiktok": "yt-dlp extraction attempted; availability depends on Vercel network access and source requirements"}


@app.get("/inspect")
@app.get("/api/inspect")
def inspect(url: str = Query(..., min_length=8, max_length=4096)):
    validate_public_url(url)
    try:
        import yt_dlp
        opts = {**ydl_options(), "skip_download": True, "extract_flat": False}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        formats = info.get("formats") or []
        usable = [f for f in formats if f.get("url") and f.get("vcodec") != "none" and f.get("acodec") != "none"]
        # Prefer progressive MP4 using broadly supported H.264 + AAC. Do not
        # promise transcoding: Vercel may not have an FFmpeg binary available.
        def browser_score(f):
            vc = (f.get("vcodec") or "").lower()
            ac = (f.get("acodec") or "").lower()
            ext = (f.get("ext") or "").lower()
            h264 = vc.startswith(("avc1", "h264"))
            aac = ac.startswith(("mp4a", "aac"))
            return (int(ext == "mp4" and h264 and aac), int(ext == "mp4"), int(h264), f.get("height") or 0, f.get("tbr") or 0)
        best = max(usable, key=browser_score, default={})
        formats_out = [{"format_id":f.get("format_id"),"ext":f.get("ext"),"height":f.get("height"),
                        "vcodec":f.get("vcodec"),"acodec":f.get("acodec"),"filesize":f.get("filesize")}
                       for f in usable[:30]]
        return {"ok": True, "title": info.get("title") or "Untitled",
                "duration": info.get("duration"), "thumbnail": info.get("thumbnail"),
                "extractor": info.get("extractor_key"), "webpage_url": info.get("webpage_url") or url,
                "preview_url": best.get("url"), "preview_mime": best.get("mime_type"),
                "width": best.get("width"), "height": best.get("height"),
                "video_codec":best.get("vcodec"),"audio_codec":best.get("acodec"),
                "container":best.get("ext"),"formats":formats_out,
                "browser_compatible":bool(best and (best.get("vcodec") or "").lower().startswith(("avc1","h264")) and (best.get("acodec") or "").lower().startswith(("mp4a","aac")))}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)[:900]}, status_code=422)


def file_chunks(path: Path, chunk_size: int = 1024 * 1024):
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            yield chunk


@app.get("/download")
@app.get("/api/download")
def download(url: str = Query(..., min_length=8, max_length=4096)):
    validate_public_url(url)
    tempdir = Path(tempfile.mkdtemp(prefix="uvd_"))
    try:
        import yt_dlp
        # Prefer a single-file progressive stream to avoid requiring FFmpeg
        # for separate audio/video merging in the Vercel runtime.
        opts = {**ydl_options(), "format": "best[ext=mp4][vcodec!=none][acodec!=none]/best[vcodec!=none][acodec!=none]",
                "outtmpl": str(tempdir / "%(title).80B.%(ext)s"),
                "restrictfilenames": True, "trim_file_name": 90,
                "max_filesize": MAX_FILE_BYTES, "continuedl": False, "nopart": True}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                raise RuntimeError("The source did not return a downloadable media file.")
        files = [x for x in tempdir.iterdir() if x.is_file() and x.stat().st_size > 0]
        if not files:
            raise RuntimeError("No output file was created.")
        path = max(files, key=lambda x: x.stat().st_size)
        if path.stat().st_size > MAX_FILE_BYTES:
            raise RuntimeError("File exceeds the configured 512 MB per-download limit.")
        name = re.sub(r'[^A-Za-z0-9._ -]+', '_', path.name)[:150] or "video.mp4"
        size = path.stat().st_size
        headers = {"Content-Disposition": f'attachment; filename="{name}"',
                   "Content-Length": str(size), "Cache-Control": "no-store"}
        cleanup = BackgroundTask(shutil.rmtree, tempdir, ignore_errors=True)
        return StreamingResponse(file_chunks(path), media_type="application/octet-stream",
                                 headers=headers, background=cleanup)
    except HTTPException:
        shutil.rmtree(tempdir, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(tempdir, ignore_errors=True)
        raise HTTPException(422, str(exc)[:900])


# Hosted interactive browser (Browserbase). The browser itself runs remotely;
# Vercel only creates sessions and performs short CDP operations.
class BrowserStartRequest(BaseModel):
    url: str

class BrowserActionRequest(BaseModel):
    session_id: str
    connect_url: str
    url: str | None = None


def browserbase_request(method: str, path: str, payload=None):
    import json
    from urllib.request import Request, urlopen
    key = os.environ.get("BROWSERBASE_API_KEY")
    if not key:
        raise HTTPException(503, "Browser is not configured. Add BROWSERBASE_API_KEY in Vercel Environment Variables.")
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request("https://api.browserbase.com/v1" + path, data=data, method=method,
                  headers={"X-BB-API-Key": key, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=25) as response:
            raw = response.read()
            return json.loads(raw.decode()) if raw else {}
    except Exception as exc:
        detail = getattr(exc, "read", lambda: b"")()
        msg = detail.decode("utf-8", "ignore")[:500] if detail else str(exc)
        raise HTTPException(502, "Browser provider error: " + msg)


def with_remote_page(connect_url: str):
    if not connect_url or not connect_url.startswith("wss://") or "browserbase" not in connect_url:
        raise HTTPException(400, "Invalid remote browser connection.")
    try:
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        browser = p.chromium.connect_over_cdp(connect_url, timeout=25000)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = context.pages[0] if context.pages else context.new_page()
        return p, browser, page
    except Exception as exc:
        raise HTTPException(502, "Could not connect to remote browser: " + str(exc)[:400])


def visible_tiktok_links(page):
    return page.evaluate("""() => {
      const out = new Map();
      for (const a of document.querySelectorAll('a[href]')) {
        const r = a.getBoundingClientRect();
        const visible = r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight;
        if (!visible) continue;
        let u; try { u = new URL(a.href, location.href); } catch { continue; }
        if (!/(^|\.)tiktok\.com$/i.test(u.hostname)) continue;
        if (!/\/@[^/]+\/video\/\d+/.test(u.pathname) && !/\/video\/\d+/.test(u.pathname)) continue;
        const url = u.origin + u.pathname;
        out.set(url, {url, title:(a.innerText || a.getAttribute('aria-label') || '').trim().slice(0,180)});
      }
      return [...out.values()];
    }""")


def release_browserbase_session(session_id: str):
    """Request a clean Browserbase session release using its documented API."""
    if not session_id:
        return
    return browserbase_request("POST", f"/sessions/{session_id}", {"status": "REQUEST_RELEASE"})


@app.post("/browser/start")
@app.post("/api/browser/start")
def browser_start(body: BrowserStartRequest):
    target = validate_public_url(body.url)
    session = browserbase_request("POST", "/sessions", {"keepAlive": True, "timeout": 3600})
    sid = session.get("id")
    connect_url = session.get("connectUrl") or session.get("connect_url")
    if not sid or not connect_url:
        raise HTTPException(502, "Browserbase created an incomplete session response (missing id/connectUrl).")
    p = browser = None
    try:
        p, browser, page = with_remote_page(connect_url)
        page.goto(target, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_timeout(2000)
        except Exception:
            pass
        debug = browserbase_request("GET", f"/sessions/{sid}/debug")
        live_url = debug.get("debuggerFullscreenUrl") or debug.get("debuggerUrl")
        if not live_url:
            raise HTTPException(502, "Browserbase session started, but no live-view URL was returned.")
        return {"ok": True, "session_id": sid, "connect_url": connect_url,
                "live_view_url": live_url, "page_title": page.title(), "page_url": page.url}
    except HTTPException:
        try:
            release_browserbase_session(sid)
        except Exception:
            pass
        raise
    except Exception as exc:
        try:
            release_browserbase_session(sid)
        except Exception:
            pass
        raise HTTPException(502, "Could not open page in cloud browser: " + str(exc)[:500])
    finally:
        if browser:
            try:
                browser.close()
            except Exception:
                pass
        if p:
            try:
                p.stop()
            except Exception:
                pass


@app.post("/browser/navigate")
@app.post("/api/browser/navigate")
def browser_navigate(body: BrowserActionRequest):
    if not body.url:
        raise HTTPException(400, "Enter a URL to navigate to.")
    target = validate_public_url(body.url)
    p = browser = None
    try:
        p, browser, page = with_remote_page(body.connect_url)
        page.goto(target, wait_until="domcontentloaded", timeout=60000)
        return {"ok": True, "page_title": page.title(), "page_url": page.url}
    except HTTPException: raise
    except Exception as exc: raise HTTPException(502, str(exc)[:500])
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        if p:
            try: p.stop()
            except Exception: pass


@app.post("/browser/collect")
@app.post("/api/browser/collect")
def browser_collect(body: BrowserActionRequest):
    p = browser = None
    try:
        p, browser, page = with_remote_page(body.connect_url)
        links = visible_tiktok_links(page)
        return {"ok": True, "page_url": page.url, "page_title": page.title(), "count": len(links), "links": links}
    except HTTPException: raise
    except Exception as exc: raise HTTPException(502, str(exc)[:500])
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        if p:
            try: p.stop()
            except Exception: pass


@app.post("/browser/scroll")
@app.post("/api/browser/scroll")
def browser_scroll(body: BrowserActionRequest):
    p = browser = None
    try:
        p, browser, page = with_remote_page(body.connect_url)
        page.evaluate("window.scrollBy(0, Math.max(500, window.innerHeight * 0.8))")
        page.wait_for_timeout(1200)
        links = visible_tiktok_links(page)
        return {"ok": True, "page_url": page.url, "count": len(links), "links": links}
    except HTTPException: raise
    except Exception as exc: raise HTTPException(502, str(exc)[:500])
    finally:
        if browser:
            try: browser.close()
            except Exception: pass
        if p:
            try: p.stop()
            except Exception: pass


@app.post("/browser/stop")
@app.post("/api/browser/stop")
def browser_stop(body: BrowserActionRequest):
    if not body.session_id:
        raise HTTPException(400, "A Browserbase session ID is required.")
    released = release_browserbase_session(body.session_id)
    return {"ok": True, "message": "Browserbase session release requested.",
            "session_status": released.get("status") if isinstance(released, dict) else None}
