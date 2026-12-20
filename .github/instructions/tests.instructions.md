---
applyTo: "tests/**/*.py"
---

# Test Guidelines (`tests/`)

- **Execution:** Run from the repository root with `python -m tests.<module>`. Inspect the selected module first: this directory contains standalone scripts, stale tests, and live integration checks, not a uniformly safe unit suite. `tests.test_llm_config` is mocked; `tests.test_webui` uses temporary files and loopback. `tests.test_deduplication` and `tests.test_cross_promotion` currently fail against the checked-in code.
- **Isolation:** Mock `OpenAI`, `telegram.Bot`, RSS/HTTP calls, and filesystem effects. Use `TemporaryDirectory` and temporary SQLite databases. Never use the real configured database, logs, stats, Telegram channels, or paid LLM endpoints in a default test.
- **Test semantics:** Assert observable outcomes and persisted states, especially that provider/API failures are not mistaken for content rejection or successful publication. Cover retries, idempotency, partial publish, invalid LLM output, URL policy, and backup integrity when those behaviors change.
- **Integration tests:** Mark and document tests that require credentials, network access, or external services. They must be explicitly opted into and must not run as a side effect of the ordinary test command.
- **Verification:** After editing `src/` or `tests/`, run `python -m compileall src tests` and the smallest safe relevant test module. Do not run every script blindly.
