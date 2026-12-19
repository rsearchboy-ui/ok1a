# V10.4.0
- Removed the hard-coded TikTok rejection; yt-dlp now attempts normal extraction from Vercel.
- Added metadata inspection and best-effort native HTML5 preview. No iframe/embed player is used.
- Changed downloads to streamed responses and raised the application file ceiling to 512 MB, subject to Vercel's 300-second Hobby function limit.
- Kept temporary-only processing and cleanup; no permanent video storage.
- Synchronized root and public frontend copies.
