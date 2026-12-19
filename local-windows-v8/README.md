# Universal Bulk Video Downloader

Local Windows application with two interfaces:
- Desktop GUI: Python Tkinter
- Browser dashboard: HTML/CSS/JavaScript served at `http://127.0.0.1:8765`

## Requirements
- Windows 10/11
- Python 3.10+ (Python 3.10.11 is suitable)
- FFmpeg recommended for MP3 extraction and best-quality merging

## Quick start
1. Extract this ZIP to a normal folder.
2. Double-click `install.bat`.
3. After installation, double-click `Start-Desktop.bat` or `Start-Browser.bat`.

The browser dashboard is local-only and binds to 127.0.0.1. Do not expose its port to the internet.

## Features
- Up to 500 URLs per batch
- Paste URLs or import TXT/CSV
- Video, MP3 audio, or video + MP3
- Best available, up to 1080p/720p/480p/360p
- Queue and job history in SQLite
- Retry failed jobs individually or in bulk, pause/resume, cancel, delete, clear completed
- Automatic retries for transient errors (3 by default, 5/15/30 second backoff)
- Duplicate URL skipping against active, paused, and completed history
- Live transfer speed and ETA when provided by the source
- 1–5 worker threads (default 3)
- Download folder setting in browser dashboard

## Important behavior / limitations
- Uses yt-dlp; supported sites and formats change over time. Keep yt-dlp updated.
- Some sites require login, cookies, age verification, or region eligibility. This app does not bypass access controls. If a site does not permit downloading, the job may fail.
- DRM-protected streams are not supported.
- Pause and cancel are cooperative: active transfers stop at the next yt-dlp progress callback. Partial data is retained when supported by the source and format.
- A batch limit is 500 URLs. Larger lists should be split into separate batches.
- The output directory defaults to `downloads` beside the app.
- In “Video + MP3” mode, yt-dlp retains the downloaded video and extracts an MP3 copy.

## Troubleshooting
- If `python` is not recognized, install Python from python.org and enable “Add Python to PATH”.
- If MP3 extraction or high-quality merging fails, install FFmpeg and add its `bin` folder to PATH. Restart the app afterwards.
- If a site changes its extraction flow, run `Update-yt-dlp.bat` and retry.
- Check `data/history.sqlite3` for persistent job history.

## Project layout
- `app.py` - shared local server, queue, SQLite, workers, desktop GUI
- `web/` - browser dashboard
- `downloads/` - output folder
- `data/` - persistent history

## URL inspection and reports
Use **Inspect URLs first** in the browser dashboard to retrieve available metadata without downloading the video. Inspection is sequential and may take time for large batches. Some platforms intentionally hide metadata or require authentication, so an inspection error is not definitive proof that a URL is deleted. Use the report button to export the current job history as CSV, which opens in Excel.


## Selective browser-assisted authentication fallback
- Direct yt-dlp download remains the default for every URL.
- The app opens Chrome only when yt-dlp reports a likely login, private-video, cookie, age-verification, or authentication requirement. Network timeouts and ordinary download errors do not launch a browser.
- After signing in to an account that is authorized to view the video, click **Retry with Chrome session**. yt-dlp reads the local Chrome profile cookies for that retry only.
- If the account does not have permission, the retry will fail; this feature does not bypass private-video permissions, DRM, or other access controls.
- Keep Chrome installed and signed in. If Chrome is already open, the app may still need to copy its cookie database; close Chrome and retry if yt-dlp reports that the cookie database is locked.

## Queue maintenance (updated)
- Remove Duplicates keeps the earliest URL entry and removes later duplicate rows. It protects active downloads.
- Duplicate detection ignores common tracking parameters such as fbclid, igsh and UTM tags.
- Clear Previous removes completed, failed, cancelled, paused and browser-required history. Queued and active jobs are retained.
- Click table headers (ID, Video/URL, Status, Progress, Speed/ETA, Error) to sort ascending/descending.
- Windows output filenames are now shortened and sanitized to reduce path-too-long and invalid-character errors.
- DNS lookup failures (including getaddrinfo / failed-to-resolve) are treated as temporary network failures and retried; browser fallback is not triggered for these errors.

## Expanded URL inspection metadata and filters (v2)
The URL inspection panel now shows substantially more yt-dlp metadata without downloading media:
- Identity: title, source URL, canonical webpage URL, video ID, platform/extractor.
- Creator: uploader/channel name, uploader ID and creator URL.
- Publishing: upload date, release timestamp, timestamp, language, live status and availability.
- Engagement: views, likes, comments and repost count where the extractor provides them.
- Content: description, tags, categories, thumbnail, age limit.
- Technical: duration (clock format and seconds), width, height, resolution, aspect ratio, FPS, dynamic range, file extension, format ID/note, protocol, video/audio codecs, audio channels, estimated/exact file size.
- Available formats: format count, detected extensions, and up to 30 available video/audio format variants with resolution, FPS, size, codecs and protocol.

### Inspection filters
Filter the inspected preview before selecting URLs to add to the download queue:
- Search across title, URL, creator, tags and description.
- Availability, platform, file extension and resolution.
- Published date from/to.
- Numeric conditions using AND or OR: duration in seconds, views, likes, comments, file size in bytes, width, height, FPS and available format count.
- Add, edit and remove numeric conditions.
- Export the currently filtered inspection results to CSV or JSON.
- Select only visible filtered results and queue selected available URLs.

Fields that a platform does not expose remain blank; yt-dlp does not guarantee every metric for every website. A detected extension/format is metadata from the extractor and does not guarantee every variant can be downloaded. Inspection continues to use `download=False` and `skip_download=True`.


## v3 project, scheduling and cache controls
- Create multiple named projects in the browser dashboard. Each project has its own URL queue/history view; the same URL can be added to different projects.
- Project downloads are stored under `<output>/<project>/<custom-subfolder>/`. Leave the custom subfolder blank to use the project folder directly. Subfolder paths are kept inside the selected output directory.
- The URL input has an **auto-clear after adding** toggle. It applies to normal queue submission, selected inspection results, and scheduled submissions.
- Schedule a batch for a future local date/time. The local scheduler runs while the downloader application is running; it is not a Windows background service and the PC/app must remain on.
- **Stop all** pauses queued and active jobs cooperatively; **Resume all** requeues paused jobs. Partial `.part` files are retained when yt-dlp supports continuation.
- **Save incomplete URLs** exports queued, downloading, processing, paused, cancelled, browser-required and failed URL rows to a TXT file.
- Cache management reports and clears yt-dlp's extractor cache only. It does not clear Chrome's general browsing cache, cookies, passwords, downloads, application history, or partial media files.
- Scheduled batches and project records are stored in SQLite alongside download history.


## v4 expanded content inspection
- Mixed batches now fall back from yt-dlp to ordinary HTML/image inspection when a URL is not a video extractor URL.
- Webpage/post metadata includes OpenGraph/Twitter title, description, canonical URL, preview image, visible page text, site name and available link/CTA text.
- Ad landing pages are heuristically labelled when common conversion/CTA phrases are present; this is not a Meta Ads Library scraper and cannot reliably identify every advertisement.
- Direct image URLs are classified as images. OCR is optional: install Pillow and pytesseract plus the separate Tesseract OCR Windows application; without these, image text remains unavailable.
- New selection filter: Selected only / Unselected only. New sorting: Selected first / Unselected first. Existing inspection filters and download queue remain.
- Social platforms may block requests, require login, or expose only partial metadata. A post URL can only be inspected to the extent its public page or yt-dlp extractor exposes it.

## v5 interface additions
- Live queue monitor: active downloads, queued/retrying count, total remaining, completed/failed totals, per-job progress, speed and ETA. Live polling can be paused with the Live updates checkbox.
- Inspection results support Detailed cards, Compact list, Grid and Thumbnails views with adjustable thumbnail size.
- Copy selected URLs and Copy unselected URLs use the current inspection filters.
- Quick download queues an individual available inspection result without selecting the full batch.
- Failed queue rows retain their per-item Retry action; bulk retry actions remain available.

## v6 inspection-result quick actions

Each inspected result now includes Preview, Open URL, Copy URL, Copy details, and Quick download (or Re-inspect for unavailable results). Preview opens an in-app modal for the extracted image/thumbnail when available; for video or webpage sources without a direct playable media URL, use Open original / Play to open the source page. The bulk Copy selected URLs and Copy unselected URLs actions operate on the currently filtered inspection results.

## v8 progressive inspection and navigation
- Inspection runs in configurable chunks of 10, 20 or 50 URLs. Each completed chunk is appended to the results and rendered immediately while later chunks continue; the server still uses parallel workers within each chunk.
- A live inspection counter reports inspected/total URLs and available/unavailable totals.
- URL filter supports case-insensitive **URL contains** and **URL does not contain** matching, combined with the existing inspection filters.
- Added **Unselect all filtered** alongside Select all filtered available.
- View, likes and comments are visible on each result card without opening Full metadata; values show a dash when the source does not provide them.
- Floating ↑ and ↓ buttons provide sticky jump-to-top and jump-to-bottom navigation.

## TikTok network compatibility test (v8 update)

The Settings area now includes **TikTok network compatibility**:

1. Click **Check TikTok connectivity** to test DNS and HTTPS reachability for TikTok web, short-link, and CDN hosts from this PC/network.
2. Optionally paste a public TikTok video URL and click **Test URL with yt-dlp**. This performs metadata inspection only; it does not download the video.
3. If the network test fails for all hosts, the PC/network cannot reach those TikTok endpoints at test time. This can be caused by ISP/DNS/firewall/routing restrictions; the tool does not bypass regional or ISP blocks.
4. If connectivity succeeds but URL inspection fails, the displayed yt-dlp error helps distinguish extractor changes, login requirements, or unavailable content.

A successful inspection means yt-dlp can read metadata for that URL; queue the URL normally to test an actual download. Only download content you own or are authorized to save.


## TikTok network diagnostics and optional proxy (follow-up update)
- Chrome and the app both timing out indicates the current direct network route cannot reach TikTok; it does not by itself identify whether the cause is ISP policy, DNS, firewall, or routing.
- The TikTok compatibility panel can now compare **Direct** with an optional **Configured proxy** route for the TikTok web, short-link and CDN hosts.
- Configure a proxy URL only if you have a legitimate proxy endpoint from a provider or your own network setup. Supported URL schemes: `http` and `https`. Examples: `http://127.0.0.1:8080`.
- Save connection settings, then run the connectivity check. A configured proxy is also passed to yt-dlp for TikTok metadata inspection and subsequent downloads. Leave the field blank to use the normal direct route.
- Proxy credentials, if embedded in the URL, are stored locally in `data/settings.json`; protect this file and do not share it. No proxy provider is bundled and no restriction bypass is guaranteed.
- A failed direct and proxy test means the selected routes are not working; verify the proxy endpoint and terms with its provider.
