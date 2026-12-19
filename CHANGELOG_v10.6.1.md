# V10.6.1 — Browserbase session lifecycle fix

- Fixed Browserbase session release: uses `POST /v1/sessions/{id}` with `{"status":"REQUEST_RELEASE"}`.
- Removed the unsupported `/v1/sessions/{id}/stop` request.
- Start failures now attempt a best-effort release without masking the original error.
- Stop endpoint validates the session ID and returns the provider's resulting status when available.
- Preserved the V10.6 frontend, URL viewer, video downloader, and TikTok visible-link collection UI.

## Deployment
Replace the existing project files with this ZIP's contents and redeploy. Keep `BROWSERBASE_API_KEY` configured server-side for Production and Preview.
