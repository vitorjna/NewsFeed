---
applyTo: "src/database.py"
---

# SQLite Persistence Guidelines

- SQLite is the application’s single-node persistence layer. Use parameterized SQL for values, keep transactions short, and close every connection/cursor on both success and failure paths.
- `get_or_create_feed()` returns `(feed_id, feed_name)`. Callers that need only an ID must unpack the tuple; do not assign it to `article.feed_id`.
- Do not swallow write failures and return a success-shaped value. Persistence errors must reach the pipeline so it cannot claim a stage transition was saved when it was not.
- Keep indexes aligned with actual queries. Add uniqueness constraints only after considering existing duplicate rows and an explicit cleanup/migration strategy.
- `_init_db()` uses `CREATE TABLE IF NOT EXISTS`; this does not migrate existing databases. Add and test a versioned migration before changing the schema.
- Keep timestamp storage/comparison consistent and timezone-defined. Do not compare local naive timestamps with UTC values.
- Use SQLite’s backup API for live backups, then test `PRAGMA integrity_check` and restore. Raw copying the main database file is not a general consistency guarantee.
- `get_pending_articles()` currently excludes `ERROR`; keep retry/dead-letter semantics synchronized with the state machine and test restart recovery.
- Use temporary databases in tests. Never modify `db/news_feed.db`, `data/news_feed.db`, or other configured application data during routine tests.
