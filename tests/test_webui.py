import os
import sqlite3
import tempfile
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
import threading
import sys
from urllib.parse import urlencode

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.config import AppConfig, EmbeddingConfig, LLMConfig, load_config
import src.webui as webui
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


def test_database_search_read_only():
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = os.path.join(tmp_dir, "articles.db")
        connection = sqlite3.connect(db_path)
        connection.execute("CREATE TABLE feeds (id INTEGER PRIMARY KEY, name TEXT)")
        connection.execute(
            "CREATE TABLE articles (id INTEGER PRIMARY KEY, title TEXT, stage TEXT, details TEXT, "
            "date_seen DATETIME, published_at DATETIME, event_day DATE)"
        )
        connection.executemany("INSERT INTO feeds (id, name) VALUES (?, ?)", [(index + 1, f"Feed {index}") for index in range(105)])
        connection.executemany(
            "INSERT INTO articles (title, stage, details, date_seen, published_at, event_day) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    f"Article {index}",
                    "NEW" if index % 2 else "PUBLISHED",
                    "matching detail " + "x" * 300 + "<script>" if index == 0 else "matching detail",
                    f"2026-12-{index % 3 + 1:02d} 10:00:00",
                    f"2026-12-{index % 3 + 1:02d} 23:00:00" if index % 2 == 0 else None,
                    f"2026-12-{index % 3 + 1:02d}",
                )
                for index in range(105)
            ],
        )
        connection.commit()
        connection.close()

        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(WebUIHandler, roots={}, database_path=db_path))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}/search"
        try:
            with urllib.request.urlopen(base) as response:
                page = response.read().decode("utf-8")
                assert "value='NEW'" in page and "value='PUBLISHED'" in page
                assert "Advanced SQL" in page
                assert "<body class='wide'>" in page
                assert "position: sticky" in page
                assert "name='operator_date_seen'" in page
                assert "name='operator_published_at'" in page
                assert "name='operator_event_day'" in page

            for column, operator, value, expected_count in (
                ("date_seen", "=", "2026-12-01", "35"),
                ("date_seen", ">", "2026-12-02", "35"),
                ("event_day", "<", "2026-12-02", "35"),
                ("published_at", "=", "2026-12-01", "18"),
            ):
                request = urllib.request.Request(
                    base,
                    data=urlencode(
                        {
                            "mode": "search",
                            "columns": column,
                            f"operator_{column}": operator,
                            f"value_{column}": value,
                        }
                    ).encode("utf-8"),
                )
                with urllib.request.urlopen(request) as response:
                    assert f"{expected_count} result(s)" in response.read().decode("utf-8")

            request = urllib.request.Request(
                base,
                data=urlencode(
                    {
                        "mode": "search",
                        "columns": "date_seen",
                        "operator_date_seen": ">= 1 --",
                        "value_date_seen": "2026-12-01",
                    }
                ).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                assert "Choose &gt;, &lt;, or = for date comparisons." in response.read().decode("utf-8")

            request = urllib.request.Request(
                base,
                data=urlencode(
                    {"mode": "search", "columns": "title", "value_title": "Article 1%"}
                ).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                page = response.read().decode("utf-8")
                assert "16 result(s)" in page
                assert "Article 104" in page

            request = urllib.request.Request(
                base,
                data=urlencode(
                    {
                        "mode": "search",
                        "columns": ["title", "stage"],
                        "value_title": "Article 1%",
                        "value_stage": "PUBLISHED",
                    },
                    doseq=True,
                ).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                page = response.read().decode("utf-8")
                assert "8 result(s)" in page
                assert "Article 10" in page and "Article 11</td>" not in page

            request = urllib.request.Request(
                base,
                data=urlencode({"mode": "search", "columns": "details", "value_details": "matching"}).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                assert "100 result(s)" in response.read().decode("utf-8")

            request = urllib.request.Request(
                base,
                data=urlencode({"mode": "advanced", "sql": "SELECT COUNT(*) AS total FROM articles"}).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                assert ">105</td>" in response.read().decode("utf-8")

            request = urllib.request.Request(
                base,
                data=urlencode(
                    {"mode": "advanced", "sql": "SELECT details FROM articles WHERE id = 1"}
                ).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                page = response.read().decode("utf-8")
                summary = page.split("<summary>", 1)[1].split("</summary>", 1)[0]
                assert "<details><summary>" in page and "Expand" in summary and "Collapse" in summary
                assert "x" * 90 not in summary
                assert "x" * 300 + "&lt;script&gt;" in page
                assert "<script>" not in page

            request = urllib.request.Request(
                base,
                data=urlencode(
                    {
                        "mode": "advanced",
                        "sql": (
                            "SELECT COUNT(*) AS joined FROM articles "
                            "JOIN feeds ON feeds.id = articles.id"
                        ),
                    }
                ).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                assert ">105</td>" in response.read().decode("utf-8")

            request = urllib.request.Request(
                base,
                data=urlencode({"mode": "advanced", "sql": "DELETE FROM articles"}).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                assert "not authorized" in response.read().decode("utf-8").lower()

            webui.MAX_SEARCH_SECONDS = 0.02
            request = urllib.request.Request(
                base,
                data=urlencode(
                    {
                        "mode": "advanced",
                        "sql": (
                            "WITH RECURSIVE numbers(n) AS (SELECT 1 UNION ALL "
                            "SELECT n + 1 FROM numbers WHERE n < 100000000) SELECT MAX(n) FROM numbers"
                        ),
                    }
                ).encode("utf-8"),
            )
            with urllib.request.urlopen(request) as response:
                assert "time limit" in response.read().decode("utf-8").lower()
        finally:
            webui.MAX_SEARCH_SECONDS = 3
            server.shutdown()
            server.server_close()

        connection = sqlite3.connect(db_path)
        assert connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 105
        connection.close()
        print("[PASS] WebUI database search tests passed")


if __name__ == "__main__":
    test_webui_endpoints()
    test_database_search_read_only()
