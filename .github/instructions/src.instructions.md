---
applyTo: "src/**/*.py"
---

# Source Code Guidelines (`src/`)

- **Package Execution:** Modules in `src/` use relative imports (`.utils`, `.config`, etc.) and must remain compatible with `python -m src.main`.
- **Configuration:** Add new config fields as typed attributes (with defaults where optional) on `AppConfig`, `FeedConfig`, `LLMConfig`, or `EmbeddingConfig` in `src/config.py`, and parse them in `load_config()`.
- **State Machine:** Any change to `Article` stages in `src/article.py` must keep `PROCESSING_STAGES` / `TERMINAL_STAGES` accurate and preserve `db.save_article(self)` after each state transition.
- **Database (`src/database.py`):** Open/close `sqlite3.connect(self.db_path)` per method with parameterized queries (`?`). Keep `PRAGMA foreign_keys = ON;` and `timestamp_format = '%Y-%m-%d %H:%M:%S'` consistent with `Article.is_old()`.
- **LLM Calls (`src/analyzer_llm.py`):** Route completions through `_call_llm_with_fallback` so primary/secondary backup models and retry-delay handling remain intact. Parse LLM JSON responses with `extract_json()`.
- **Telegram (`src/publisher.py`):** Format markdown summaries with `format_markdown_as_html()` and send using `ParseMode.HTML`. Respect `dev_mode` by skipping actual Telegram API calls while logging the skipped publish.
