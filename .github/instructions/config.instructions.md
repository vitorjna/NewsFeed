---
applyTo: "config/**/*.yaml"
---

# Configuration Guidelines (`config/`)

- **Schema Template:** `config/config.example.yaml` is the tracked reference template. When changing `src/config.py`, update the example with placeholders and keep field defaults and validation behavior consistent.
- **Sensitive Data:** Never commit or print real tokens, API keys, private channel IDs, or credential-bearing local YAML. Check `.gitignore` for every local config variant and runtime DB directory; the current ignore list does not cover all variants or `db/`.
- **Validation:** Reject malformed top-level data, missing required keys, wrong field types, invalid score ranges, non-positive timeouts/intervals, and unsupported URL schemes with a key-specific startup error. Use `yaml.safe_load`.
- **Paths:** Resolve relative paths predictably from the documented working directory. Handle a database filename with no parent directory, and avoid constructing output paths directly from unsanitized theme/source values.
- **Theme Overrides:** Each item under `themes` inherits global `min_relevance_score`, `min_importance_score`, and `min_urgency_score` unless overridden per theme.
- **Secrets Interface:** The current loader reads YAML and does not implement environment-variable interpolation. If adding secret injection, document precedence and test missing/empty values without logging their contents.
