---
applyTo: "README.md,requirements.txt,.gitignore"
---

# Documentation and Dependency Guidelines

- Keep README commands aligned with actual package execution (`python -m src.main`), threshold semantics, Docker Compose behavior, and configuration defaults.
- Explain the required working directory and distinguish safe unit tests from network/credential-dependent integration scripts.
- Keep runtime databases, logs, stats, and local secret-bearing config variants out of Git. The tracked YAML example must contain placeholders only; check `git status` before staging.
- Pin direct dependencies and test the supported Python version. Review transitive/security updates rather than blindly upgrading production pins.
- Do not claim CI, Docker image builds, environment-variable secret support, or successful retries unless the repository implements and tests them.
