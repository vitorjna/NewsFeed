---
applyTo: "config/**/*.yaml"
---

# Configuration Guidelines (`config/`)

- **Schema Template:** `config/config.example.yaml` is the tracked reference template. Whenever adding, renaming, or removing keys in `src/config.py`, update `config/config.example.yaml` with placeholder values (`YOUR_TELEGRAM_BOT_TOKEN`, `YOUR_PRIMARY_API_KEY`, etc.).
- **Sensitive Data:** Never commit real tokens, API keys, or private channel IDs in `config/config.example.yaml` or other tracked files.
- **Theme Overrides:** Each item under `themes` inherits global `min_relevance_score`, `min_importance_score`, and `min_urgency_score` unless overridden per theme.
