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

Run all commands from the repository root (`c:\dev\code\NewsFeed` or `/app` in Docker):

- **Start app:** `python -m src.main` (or `start.bat` on Windows)
- **Syntax/bytecode check:** `python -m compileall src tests` (or `compile.bat`)
- **Run a test module:** `python -m tests.test_llm_config` (see `tests/` for available modules)
- **Docker:** `docker-compose up -d --build`

## Article Processing Pipeline

`Article.process()` in `src/article.py` advances each article through stages and persists to SQLite after every transition so cycles can resume safely:

1. `NEW` → `SCORE`: Scores `relevance`, `importance`, and `urgency` (1–10) against `theme.prompt_focus`. Selection requires all scores ≥ threshold, or `relevance` ≥ threshold with `importance`/`urgency` within 1 point if their sum meets the combined threshold.
2. `DEDUP`: Compares embeddings against recent published articles (`duplicate_check_days`).
3. `SUMMARY`: Fetches full text (must be `750`–`20000` chars) and generates `short_summary` and `long_summary`.
4. `HASHTAGS`: Generates hashtags, falling back to `theme.default_hashtags` if fewer than 3 chars are returned.
5. `PUBLISH` → `PUBLISHED`: Sends HTML-formatted post to `channel_id` and posts `long_summary` as a reply in the linked discussion group (skipped when `dev_mode: true`).
6. Terminal states: `PUBLISHED`, `DUPLICATE`, `REJECTED`, `SKIPPED` (older than `max_article_age_hours`), `ERROR`.

## Key Conventions

- **Imports:** Keep `src/` modules using package-relative imports (e.g., `from .utils import setup_logger`).
- **Logging:** Create module loggers with `setup_logger("ModuleName")` and register debug-level propagation in `NewsFeedApp.__init__` when adding new modules.
- **LLM Endpoints:** `NewsAnalyzer` supports primary, secondary, and embedding clients each with an optional backup. Google Gemini OpenAI-compatible endpoints (`"google" in base_url.lower()`) have special handling in `analyzer_llm.py` and a 4s rate-limit delay in `main.py`.
- **Secrets:** Never commit real `telegram_bot_token` or API keys. Update `config/config.example.yaml` alongside `src/config.py` when adding config fields.
