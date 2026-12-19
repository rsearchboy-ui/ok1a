# V10.6 — Hosted cloud browser

- Added a Cloud browser tab with a real remote Chromium session powered by Browserbase.
- Added open/navigate, embedded live view, scroll-and-collect, collect-visible-links, copy, export TXT, and stop-session controls.
- Added backend endpoints for Browserbase session lifecycle and Playwright CDP actions.
- Added `BROWSERBASE_API_KEY` configuration instructions.
- Session connection credentials are kept in frontend memory only.
- TikTok link extraction is limited to visible video anchors in the loaded DOM.
