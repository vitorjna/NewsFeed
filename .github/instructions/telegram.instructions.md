---
applyTo: "src/publisher.py,src/bot_manager.py,src/cross_promoter.py"
---

# Telegram Integration Guidelines

- Treat Telegram sends as external side effects. `TelegramPublisher.publish()` currently catches `TelegramError`; callers must not interpret a normal return as proof of delivery until that contract is corrected.
- Preserve the channel message ID and discussion reply ID as separate state. A channel post may succeed while linked-group discovery or the long-summary reply fails; retries must not blindly duplicate the channel post.
- Handle Telegram `RetryAfter` explicitly. Do not retry a rate-limited photo as text unless that fallback is intentional and the rate limit is respected.
- Enforce Telegram's current caption/message limits and validate media responses/URLs. Use the supported parse mode and HTML-escape untrusted title, source, summary, and URL fields before formatting.
- `dev_mode` must make zero Telegram API calls. Keep an intentional skip distinct from a delivered publication in persisted state and statistics.
- `get_updates()` is currently used to discover the forwarded discussion message. Test this behavior against the supported Bot API/library version and do not assume it is compatible with another polling/webhook consumer.
- Unit tests must use `AsyncMock`/fake bots and assert API call counts and article state for success, 429, network error, invalid image, partial publication, and dev mode.
