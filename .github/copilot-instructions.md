# NewsFeed — Copilot Instructions

Automated RSS news aggregator that fetches articles, scores and summarizes them via OpenAI-compatible LLMs, deduplicates with embeddings, and publishes to Telegram channels and linked discussion groups.

## Project Structure

- `src/` — Core application package (uses relative imports; run via `python -m src.main`):
  - `main.py` — `NewsFeedApp` scheduler loop, `run_cycle()`, nightly maintenance (`03:00`), Docker healthcheck heartbeat (`/tmp/newsfeed_heartbeat`).
  - `article.py` — `Article` dataclass and stage state machine.
  - `analyzer_llm.py` — `NewsAnalyzer` (scoring, summaries, hashtags, embedding-based deduplication, primary/backup client fallbacks).
  - `fetcher.py` — `FeedFetcher` (RSS parsing via `feedparser`, full-text extraction via `trafilatura` with `requests`/`cloudscraper` fallbacks).
  - `database.py` — `DatabaseManager` (SQLite persistence for `feeds` and `articles`, maintenance, stats export).
  - `publisher.py` — `TelegramPublisher` (channel post + linked discussion group reply).
  - `bot_manager.py` — `TelegramBotManager` wrapper for `python-telegram-bot`.
  - `cross_promoter.py` — `CrossPromoter` for channel cross-promotion.
  - `config.py` — YAML loader (`load_config`) and dataclasses (`AppConfig`, `FeedConfig`, `LLMConfig`, `EmbeddingConfig`).
  - `utils.py` — `setup_logger`, `extract_json`, `clean_html`, `format_markdown_as_html`, `extract_retry_delay`.
- `config/` — `config.example.yaml` (tracked template) and environment configs (`config.yaml`, `config-dev.yaml`, `config-prod.yaml`).
- `tests/` — Standalone verification scripts and unit tests (run via `python -m tests.<module>`).
- `utils/` — Operational scripts (`analyze_llm.py`, `copy_data.py`, `export_statistics.py`, `generate_charts.py`).
- `docker-compose.yml` & `entrypoint.sh` — Python 3.14-slim container with `autoheal` healthcheck.

## Commands

Run commands from the repository root (`C:\dev\code\NewsFeed` or `/app` in Docker):

- **Start app:** `python -m src.main` (or `start.bat` on Windows). Do not use `python src/main.py`; package-relative imports require module execution.
- **Syntax/bytecode check:** `python -m compileall src tests` (or `compile.bat`).
- **Safe targeted tests:** `python -m tests.test_llm_config` and `python -m tests.test_webui`. Inspect any other test module before running it: some call live services or modify local data. The deduplication and cross-promotion scripts currently fail against the application API.
- **Docker:** `docker-compose up -d`. Compose currently uses a base Python image and bind-mounts the repository; there is no project Dockerfile/build target, so `--build` does not build the app image.

## Trust Boundaries and Current Operational Hazards

- Treat RSS fields and scraped article text as untrusted input. Validate outbound URLs and redirects, constrain downloads, delimit article text in prompts, validate LLM output, and HTML-escape Telegram text.
- The WebUI currently has no authentication, serves logs/database/stats, and binds to `0.0.0.0`; Compose publishes its port. Do not expose it to untrusted networks. It no longer serves the config directory, but it can still expose runtime data even though it blocks path traversal.
- Local config variants and the active database directory may not be ignored by Git. Check `.gitignore` and `git status` before staging; never print or copy real credentials into docs, tests, logs, or review output.
- The container entrypoint currently installs packages and runs `git pull` at startup. Treat deployments as mutable/non-reproducible; do not claim a tested immutable image or pinned source revision.
- The healthcheck heartbeat is scheduled on the same thread as article cycles. A recent heartbeat does not prove a successful fetch, analysis, or publish.

## Article Processing Pipeline

`Article.process()` in `src/article.py` advances each article through stages and persists after transitions. This supports resuming ordinary in-flight work, but does not make remote publishing atomic or exactly-once:

1. `NEW` → `SCORE`: Scores `relevance`, `importance`, and `urgency` (1–10) against `theme.prompt_focus`. Current selection requires all three thresholds, or relevance at threshold plus the specific one-point importance/urgency fuzzy rule. Do not rely on the README's stale “any score” description.
2. `DEDUP`: Compares embeddings against recent published articles (`duplicate_check_days`).
3. `SUMMARY`: Fetches full text (must be `750`–`20000` chars) and generates `short_summary` and `long_summary`.
4. `HASHTAGS`: Generates hashtags, falling back to `theme.default_hashtags` if fewer than 3 chars are returned.
5. `PUBLISH` → `PUBLISHED`: Attempts a channel post and then a discussion follow-up. A channel send may succeed before the database transition is saved, and the current publisher suppresses some Telegram errors; verify success semantics before changing this path.
6. Terminal states include `PUBLISHED`, `DUPLICATE`, `REJECTED`, `SKIPPED`, and `ERROR`. The pending query excludes `ERROR`, so current errors are not automatically retried.

`dev_mode` prevents Telegram API calls in `TelegramPublisher`, but `Article.process()` currently records a normal return as `PUBLISHED`. Preserve the distinction between an intentional skip and a real delivery when changing this behavior.

## Key Conventions

- **Imports:** Keep `src/` modules using package-relative imports (e.g., `from .utils import setup_logger`).
- **Logging:** Create module loggers with `setup_logger("ModuleName")` and register debug-level propagation in `NewsFeedApp.__init__` when adding new modules. Logger handlers are initialized at import time and shared; custom `logs_folder` configuration is currently not reliably applied.
- **LLM Endpoints:** `NewsAnalyzer` supports primary, secondary, and embedding clients each with an optional backup. Google Gemini OpenAI-compatible endpoints (`"google" in base_url.lower()`) have special handling in `analyzer_llm.py` and a 4s rate-limit delay in `main.py`.
- **Secrets:** Never commit real `telegram_bot_token` or API keys. Update `config/config.example.yaml` alongside `src/config.py` when adding config fields, and update ignore rules for local variants/runtime data. The current loader reads YAML; do not claim environment-variable support unless it is implemented.
