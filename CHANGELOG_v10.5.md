# V10.5 — Codec-aware preview and URL viewer
- Inspect now reports container, video codec, audio codec, and browser compatibility hint.
- Preview selection prefers progressive H.264/AVC + AAC formats where available.
- Download extraction prefers a progressive single-file format to avoid FFmpeg merge dependency in Vercel.
- Added a multi-URL viewer tab with sequential inspect, preview, source-page opening, and per-item download.
- No transcoding is claimed: unsupported source codecs remain original and may not preview in every browser.
