# Universal Bulk Video Downloader — Vercel Edition v10.4.0

## Vercel-hosted features
- Static frontend and FastAPI/yt-dlp API are deployed together from this repository.
- Sequential queue: one source URL per Vercel Function invocation.
- Inspect endpoint returns metadata and a best-effort direct preview format; the frontend uses a native HTML5 video player, not an iframe/embed.
- Download endpoint writes to invocation temporary storage and streams the file to the browser. Temporary files are removed after the response completes; no permanent video storage or database is configured.
- TikTok is no longer hard-blocked in the backend. The Vercel function attempts ordinary yt-dlp extraction. Success is not guaranteed: TikTok may deny datacenter IPs, require access unavailable to the function, or change its extraction flow. This build does not bypass login, DRM, private-content restrictions, or regional controls.
- The Chrome extension remains an optional helper for collecting links visible on TikTok pages you can access in Chrome. It is not required for the Vercel API downloader.

## Important Vercel limits
- Hobby Fluid Compute functions: up to 300 seconds per invocation. A 285-second browser timeout is used to leave a margin. See https://vercel.com/docs/functions/configuring-functions/duration.
- Non-streamed function responses are limited to 4.5 MB; this build streams downloaded files to avoid that response-body ceiling. Streaming still consumes function duration and temporary disk while the function is running. See https://vercel.com/docs/errors/function_response_payload_too_large.
- Per-file application ceiling: 512 MB. This is a guardrail, not a promise that a 512 MB file will finish within 300 seconds.
- Large/slow videos, segmented formats, sources requiring cookies, and TikTok requests blocked from Vercel may fail. Native preview URLs can expire or be rejected by the source; use Download if preview fails.
- Browser receives the response as a Blob before starting the local download, so large files use browser memory. The user's device stores the final download; Vercel does not retain it permanently.
- Vercel Hobby is intended for personal, non-commercial use; check current plan terms and usage.

## Deploy
1. Extract the ZIP and upload its contents (not the containing folder) to a new Git repository.
2. Import that repository into a new Vercel project.
3. Root Directory: `./`; Framework Preset: FastAPI; install command: `pip install -r requirements.txt` if prompted. No custom build command is required.
4. Deploy and test `/api/health`, `/api/inspect?url=...`, and `/api/download?url=...`.

## API routes
- `GET /api/health` (also `/health`)
- `GET /api/inspect?url=...` (also `/inspect`)
- `GET /api/download?url=...` (also `/download`)

## Security and usage
- Rejects non-public destination IPs to reduce SSRF risk.
- Do not put personal cookies, passwords, or account tokens in Vercel environment variables.
- Only download material you own or are authorized to download. No DRM or access-control circumvention.


## V10.5 codec-aware viewing
The web UI includes a multi-URL viewer and codec details. The extractor prefers progressive MP4 H.264/AAC when the source offers it. This is format selection, not transcoding; unsupported codecs may still fail in some browsers. Vercel does not guarantee FFmpeg availability.


## V10.6 hosted cloud browser

The Cloud browser tab uses Browserbase-hosted Chromium. Create a Browserbase account, copy its API key, then add `BROWSERBASE_API_KEY` in Vercel Project Settings → Environment Variables for the Production (and Preview, if needed) environment. Redeploy after saving. Open the Cloud browser tab, enter a public URL, and click Open in cloud browser. The live browser view is displayed in the page. Scroll the page, then use Collect visible links or Scroll down + collect. Links are deduplicated in the browser tab and can be copied or exported as TXT.

The Browserbase API key is read only by the Vercel backend. The session connection URL is held in page memory for the current tab and is not saved to local storage. Stop the session when finished. Browserbase account usage, session time, concurrent-session limits, and TikTok access/login restrictions apply. The app collects only TikTok video links present in the loaded page DOM; it does not bypass login, regional restrictions, private content, or access controls.


## V10.6.1 Browserbase session fix

The cloud browser now releases sessions using Browserbase's supported session update endpoint (`POST /v1/sessions/{id}` with `status: REQUEST_RELEASE`). The previous `/stop` route returned 404. Keep `BROWSERBASE_API_KEY` configured as a server-side Vercel environment variable, then redeploy.
