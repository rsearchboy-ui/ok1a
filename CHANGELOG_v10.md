# V10 changes
- Replaced the embed-only Viewer tab with a TikTok visible-link collector dashboard.
- Added Chrome Manifest V3 companion extension under `chrome-extension/`.
- Extension accepts multiple TikTok profile URLs and opens them one at a time.
- Content script observes TikTok pages and collects only visible `/@user/video/<id>` card links as they appear during normal browsing/scrolling.
- Attempts to read visible view counts from card text; unknown counts are preserved as unknown.
- Extension popup supports sorting by views or collection time, copying URLs, JSON export, and clearing collected records.
- Vercel dashboard imports extension JSON, deduplicates, sorts by known visible views, copies URLs, and exports CSV.
- Does not use iframe embedding, reverse proxying, remote browser sessions, or regional restriction bypasses.
- Original Windows v8 project remains included unchanged.
