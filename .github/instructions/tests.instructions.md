---
applyTo: "tests/**/*.py"
---

# Test Guidelines (`tests/`)

- **Execution:** Run tests as modules from the repository root, e.g. `python -m tests.test_llm_config` or `python -m tests.test_scores_db`.
- **Isolation:** Prefer mocking external dependencies (`OpenAI`, `telegram.Bot`, network/RSS calls) and using temporary/in-memory SQLite databases rather than mutating production `data/` or calling live APIs in unit tests.
- **Verification:** After editing `src/` or `tests/`, run `python -m compileall src tests` (or `compile.bat`) and the relevant `python -m tests.<module>` scripts.
