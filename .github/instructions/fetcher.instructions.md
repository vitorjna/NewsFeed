---
applyTo: "src/fetcher.py"
---

# RSS and Scraping Guidelines

- Feed URLs, entry links, titles, summaries, and image URLs originate outside the process and are untrusted. Skip malformed entries safely without treating a missing feed title/date as current content.
- Restrict outbound schemes to HTTP(S), reject loopback/private/link-local/reserved destinations, and re-check every redirect target. Apply policy to feed downloads and article extraction.
- Use explicit connect/read timeouts and a maximum response size. Do not assume a library default protects against slow responses or oversized feeds/pages; keep parsing memory bounded.
- Reuse HTTP sessions where appropriate, set a clear application User-Agent, and handle 403/429/5xx distinctly without infinite retries.
- Normalize RSS dates from UTC into the application’s chosen timezone representation. `time.mktime()` interprets input as local time and shifts UTC feed timestamps on non-UTC hosts.
- Preserve `FeedPost`/`Article` field contracts, especially `feed_id`; `DatabaseManager.get_or_create_feed()` returns both ID and name.
- Test malformed XML, missing title/link/date, duplicate link, encoding, redirect-to-private, timeout, oversized body, and timezone cases with mocks/local fixtures—not public sites.
