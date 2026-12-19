# v9.1 update

- One URL per Vercel Function request.
- Sequential browser-side queue: wait for each response/failure before starting the next URL.
- 285-second client timeout per item; timeout is marked and queue proceeds.
- Per-item HTTP 408/504 and other errors do not stop the rest of the batch.
- Reduced server response file cap from 50 MB to 4 MB because Vercel Function request/response payloads are limited to 4.5 MB.
- Updated diagnostics and UI warnings to explain the 4 MB cap and 300-second function ceiling.
- TikTok server-side downloads remain disabled; official client-side embed remains in Viewer.
- Original Windows v8 folder remains unchanged.
