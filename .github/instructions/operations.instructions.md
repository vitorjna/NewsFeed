---
applyTo: "utils/**/*.py,docker-compose.yml,entrypoint.sh,*.bat"
---

# Operations and Utility Guidelines

- Review side effects before running scripts. LLM utilities may call a live provider by default; extraction scripts access public URLs; restore utilities can delete application directories; statistics/logger tests may write to local runtime paths.
- Use explicit opt-in for network, paid API, destructive restore, and production-data operations. Default tests and checks must be offline and isolated.
- Compose currently uses `python:3.14.4-slim`, bind-mounts the repository, publishes WebUI port `6397`, and defines no project `build`/Dockerfile. Keep documentation consistent with that behavior.
- `entrypoint.sh` currently installs Git/dependencies and pulls mutable source at startup. For deployment changes, prefer an immutable image built from a reviewed commit; do not add more startup-time mutation.
- Run the app as non-root with only required writable paths. Treat `/var/run/docker.sock` as host-administrator access and pin operational image versions.
- The healthcheck reads a heartbeat written by the scheduler, not proof of successful pipeline progress. Update deployment and app health semantics together.
- Use SQLite backup APIs for database snapshots. Keep destructive restore tooling explicit, validate backups before replacing live data, and preserve the current destination until a restore succeeds.
- Keep dependencies pinned in `requirements.txt`; run dependency and compatibility checks when changing versions. Do not claim `docker-compose up --build` builds the service unless a build target is added.
