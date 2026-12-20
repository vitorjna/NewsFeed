---
applyTo: "src/webui.py"
---

# WebUI Security Guidelines

- The WebUI is a file browser for logs, database, and stats—not an authenticated admin console. Current code binds to `0.0.0.0` and has no authentication. Do not expose it to an untrusted network.
- Never register the config directory or serve secret-bearing config files. Keep an explicit allowlist of non-sensitive roots even if path traversal is blocked. Prefer a loopback-only default; add authentication before any remote access.
- Preserve canonical path containment checks and test encoded traversal, symlinks, Windows path separators, invalid roots, and cross-drive paths.
- Bound file listing/download behavior where needed and escape values used in HTML or HTTP headers. Do not include secret contents in errors or logs.
- Tests should bind only to loopback, use temporary roots, and verify denied access as well as successful safe-file access.
