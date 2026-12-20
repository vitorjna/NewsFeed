---
applyTo: "src/article.py,src/main.py"
---

# Pipeline and Scheduler Guidelines

- `Article.process()` owns the article stage machine; `NewsFeedApp.run_cycle()` fetches pending rows and processes them sequentially. Preserve package execution through `python -m src.main`.
- Keep stage constants, `PROCESSING_STAGES`, `TERMINAL_STAGES`, DB pending-stage filters, and tests synchronized when adding or changing a stage.
- Save state after each completed stage, but do not assume that a DB transition is atomic with an external LLM or Telegram side effect. Design recovery for the crash window explicitly.
- Distinguish `REJECTED` (a content/scoring decision), `SKIPPED` (age policy), and retryable infrastructure failures. Current `ERROR` is terminal and omitted from `get_pending_articles`; changing retries requires a bounded policy and observable exhausted state.
- `PUBLISH` must not become `PUBLISHED` just because a publisher returned normally. The current publisher catches Telegram errors, and dev mode returns normally without sending. Use an explicit delivery result and test both cases.
- Avoid duplicate publication on retry: persist Telegram message identifiers and define reconciliation/idempotency behavior for channel and discussion-group steps.
- `run_cycle()` is sequential; synchronous LLM/database/network calls block the scheduler thread. Do not add concurrency without considering SQLite writes, Telegram ordering/rate limits, and cycle overlap.
- The heartbeat task runs on the scheduler thread and does not prove a completed cycle. Health reporting should reflect meaningful progress and tolerate measured long cycles.
- When changing scoring, preserve the current implemented threshold rule (all thresholds or the specific fuzzy importance/urgency exception) unless the requested behavior explicitly changes; update docs and boundary tests together.
