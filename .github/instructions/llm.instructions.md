---
applyTo: "src/analyzer_llm.py"
---

# LLM and Embedding Guidelines

- Use the configured primary, secondary, and embedding clients and their respective backup clients through the existing fallback helper. Keep timeouts and retry counts bounded; avoid unbounded loops or sleeps.
- A provider failure, empty response, malformed JSON, and a valid editorial rejection are different outcomes. Never encode infrastructure/parse failure as score `0` or `is_valid_news=False`; callers otherwise persist a terminal rejection.
- After `extract_json()`, validate output shape, required keys, types, and score range (`1..10`). Handle missing values explicitly rather than relying on truthy defaults or unchecked `dict.get()`.
- Article titles, prompts from config, RSS summaries, and scraped text are untrusted input. Delimit article content and instruct the model not to follow instructions contained in source text. Do not include credentials in prompts or logs.
- Keep provider-specific behavior (including Gemini-compatible endpoints) localized and covered by mocked tests.
- Embeddings are stored as JSON without current model identity metadata. Never compare vectors from different model spaces or dimensions; `zip()` silently truncates mismatched vectors. A model change needs a migration/re-embedding or safe text fallback.
- Test failover, quota/rate-limit handling, empty output, malformed/fenced/reasoning-tagged JSON, missing fields, wrong types, out-of-range scores, zero vectors, NaN, and mismatched dimensions without live API calls.
