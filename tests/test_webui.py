import os
import tempfile
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
import threading
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.config import AppConfig, EmbeddingConfig, LLMConfig, load_config
from src.webui import WebUIHandler, start_webui


def _make_config(tmp_dir: str, port: int = 0) -> tuple[AppConfig, str]:
    logs_dir = os.path.join(tmp_dir, "logs")
    config_dir = os.path.join(tmp_dir, "config")
    data_dir = os.path.join(tmp_dir, "data")
    stats_dir = os.path.join(tmp_dir, "stats")
    os.makedirs(logs_dir, exist_ok=True)
    os.makedirs(config_dir, exist_ok=True)
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(os.path.join(stats_dir, "2026-11"), exist_ok=True)

    with open(os.path.join(logs_dir, "app.log"), "w", encoding="utf-8") as f:
        f.write("2026-12-08 INFO started\n")
    with open(os.path.join(data_dir, "news_feed.db"), "wb") as f:
        f.write(b"SQLite format 3\x00")
    with open(os.path.join(stats_dir, "2026-11", "summary.txt"), "w", encoding="utf-8") as f:
        f.write("total=5\n")

    config_path = os.path.join(config_dir, "config.yaml")
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(
            "telegram_bot_token: 'tok'\n"
            "llm:\n"
            "  primary_model: 'm1'\n"
            "themes:\n"
            "  - name: 't1'\n"
            "    channel_id: '1'\n"
            "    feeds: ['http://example.com/rss']\n"
        )

    loaded = load_config(config_path)
    assert loaded.webui_port == 6397

    cfg = AppConfig(
        telegram_bot_token="tok",
        llm=LLMConfig("k", "http://x", "m", 10, "k", "http://x", "m", 10),
        embeddings=EmbeddingConfig("k", "http://x", "m", 10),
        fetch_interval_minutes=15,
        max_article_age_hours=8,
        database_path=os.path.join(data_dir, "news_feed.db"),
        backup_folder="",
        logs_folder=logs_dir,
        stats_folder=stats_dir,
        min_relevance_score=8,
        min_importance_score=7,
        min_urgency_score=7,
        themes=[],
        webui_port=port,
    )
    return cfg, config_path


def test_webui_endpoints():
    with tempfile.TemporaryDirectory() as tmp_dir:
        cfg, config_path = _make_config(tmp_dir)
        roots = {
            "logs": cfg.logs_folder,
            "database": os.path.dirname(cfg.database_path),
            "stats": cfg.stats_folder,
        }
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(WebUIHandler, roots=roots))
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            base = f"http://127.0.0.1:{port}"

            with urllib.request.urlopen(f"{base}/") as resp:
                html_body = resp.read().decode("utf-8")
                assert resp.status == 200
                for section in ("Logs", "Database", "Stats"):
                    assert section in html_body
                assert "Config" not in html_body

            try:
                urllib.request.urlopen(f"{base}/browse/config")
                assert False, "Expected 404 for the removed config section"
            except urllib.error.HTTPError as err:
                assert err.code == 404

            try:
                urllib.request.urlopen(f"{base}/file/config/config.yaml")
                assert False, "Expected 404 for the removed config file route"
            except urllib.error.HTTPError as err:
                assert err.code == 404

            with urllib.request.urlopen(f"{base}/browse/logs") as resp:
                assert "app.log" in resp.read().decode("utf-8")

            with urllib.request.urlopen(f"{base}/browse/stats/2026-11") as resp:
                assert "summary.txt" in resp.read().decode("utf-8")

            with urllib.request.urlopen(f"{base}/file/logs/app.log") as resp:
                assert "text/plain" in resp.headers["Content-Type"]
                assert resp.headers["Content-Disposition"].startswith("inline;")
                assert "INFO started" in resp.read().decode("utf-8")

            with urllib.request.urlopen(f"{base}/file/logs/app.log?download=1") as resp:
                assert resp.headers["Content-Disposition"].startswith("attachment;")

            with urllib.request.urlopen(f"{base}/file/database/news_feed.db") as resp:
                assert resp.headers["Content-Disposition"].startswith("attachment;")
                assert resp.read().startswith(b"SQLite format 3")

            try:
                urllib.request.urlopen(f"{base}/file/logs/..%2Fconfig%2Fconfig.yaml")
                assert False, "Expected 403 for path traversal"
            except urllib.error.HTTPError as err:
                assert err.code == 403
        finally:
            server.shutdown()
            server.server_close()

        assert start_webui(cfg) is None
        print("[PASS] WebUI tests passed")


if __name__ == "__main__":
    test_webui_endpoints()
