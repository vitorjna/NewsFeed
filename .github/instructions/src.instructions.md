---
applyTo: "src/**/*.py"
---

# Source Code Guidelines (`src/`)

- **Package Execution:** Modules in `src/` use relative imports (`.utils`, `.config`, etc.) and must remain compatible with `python -m src.main`.
- **Configuration:** Add typed fields to the appropriate dataclass and parse them in `load_config()`. Validate shape, type, and operational range at startup; update the sanitized example and ignore rules when the configuration contract changes.
- **State Machine:** Keep `PROCESSING_STAGES` / `TERMINAL_STAGES` accurate and persist every transition. Persistence does not make Telegram side effects atomic: model delivery outcomes explicitly, distinguish transient failures from editorial rejection, and test crash/retry behavior.
- **SQLite:** Use parameterized queries and close connections on all paths. Preserve foreign-key behavior and a consistent timestamp convention. Add an explicit migration before changing an existing schema; `CREATE TABLE IF NOT EXISTS` alone does not migrate it.
- **LLM Calls:** Route completions through `_call_llm_with_fallback`; preserve bounded retries and primary/backup routing. Parse with `extract_json()`, then validate required fields/types/ranges. Do not turn provider or parse failures into normal low scores or valid-news decisions.
- **Telegram:** Escape untrusted text and link attributes before `ParseMode.HTML`; handle caption/message size and `RetryAfter`. Do not swallow send failures if the caller uses normal return as delivery success. Dev-mode skip must remain distinct from a real publication in persisted state.
- **Outbound HTTP:** Treat feed URLs and article links as untrusted. Restrict schemes/addresses, revalidate redirects, set timeouts, and bound response sizes.
- **Logging:** Avoid logging credentials, full scraped documents, or raw provider payloads. Account for module-level logger initialization before changing configured log paths.

Module-specific rules are in the matching files under `.github/instructions/`.
