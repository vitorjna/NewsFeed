import html
import mimetypes
import os
import sqlite3
import threading
import time
import urllib.parse
from datetime import datetime
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional, Sequence, Tuple
from .utils import setup_logger

logger = setup_logger("WebUI")

TEXT_EXTENSIONS = {".log", ".txt", ".yaml", ".yml", ".json", ".csv", ".md", ".conf", ".ini", ".py", ".sh"}
MAX_SEARCH_SECONDS = 3
MAX_SEARCH_RESULTS = 100
MAX_POST_BYTES = 65536
CATEGORY_VALUE_LIMIT = 25
RESULT_PREVIEW_LENGTH = 72


def _format_size(size_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024 or unit == "GB":
            return f"{size_bytes:.1f} {unit}" if unit != "B" else f"{size_bytes} B"
        size_bytes /= 1024
    return f"{size_bytes} B"


def _resolve_safe_path(roots: Dict[str, str], section: str, rel_path: str) -> Optional[str]:
    """Resolves a relative path within a named root directory, blocking path traversal."""
    if section not in roots:
        return None
    base_dir = os.path.realpath(roots[section])
    clean_rel = urllib.parse.unquote(rel_path).lstrip("/\\")
    target = os.path.realpath(os.path.join(base_dir, clean_rel)) if clean_rel else base_dir
    if os.path.commonpath([base_dir, target]) != base_dir:
        return None
    return target


class WebUIHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, roots: Dict[str, str], database_path: Optional[str] = None, **kwargs):
        self.roots = roots
        self.database_path = database_path
        super().__init__(*args, **kwargs)

    def log_message(self, format, *args):
        logger.debug(f"[WebUI] {self.address_string()} - {format % args}")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "":
            self._serve_home()
            return
        if path == "/search":
            self._serve_search()
            return

        parts = path.lstrip("/").split("/", 2)
        action = parts[0]
        section = parts[1] if len(parts) > 1 else ""
        rel_path = parts[2] if len(parts) > 2 else ""

        if action not in ("browse", "file") or section not in self.roots:
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        target = _resolve_safe_path(self.roots, section, rel_path)
        if target is None:
            self.send_error(HTTPStatus.FORBIDDEN, "Access denied")
            return

        if not os.path.exists(target):
            self.send_error(HTTPStatus.NOT_FOUND, "Path not found")
            return

        if action == "browse":
            if os.path.isdir(target):
                self._serve_directory(section, rel_path, target)
            else:
                self._serve_file(target, force_download=False)
            return

        if os.path.isdir(target):
            self.send_error(HTTPStatus.BAD_REQUEST, "Cannot download a directory")
            return

        force_download = query.get("download", ["0"])[0] == "1"
        self._serve_file(target, force_download=force_download)

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != "/search" or not self.database_path:
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid request")
            return
        if content_length <= 0 or content_length > MAX_POST_BYTES:
            self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Invalid request size")
            return

        try:
            form = urllib.parse.parse_qs(
                self.rfile.read(content_length).decode("utf-8"),
                keep_blank_values=True,
                max_num_fields=100,
            )
        except (UnicodeDecodeError, ValueError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid form data")
            return

        try:
            if form.get("mode", ["search"])[0] == "advanced":
                sql = form.get("sql", [""])[0].strip()
                if not sql:
                    raise ValueError("Enter a read-only SQL query.")
                columns, rows = _run_readonly_query(self.database_path, sql)
            else:
                columns, rows = self._run_article_search(form)
            results = _render_results(columns, rows)
            self._serve_search(results=results)
        except ValueError as exc:
            self._serve_search(error=str(exc))
        except sqlite3.Error as exc:
            if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT:
                message = f"Query exceeded the {MAX_SEARCH_SECONDS}-second time limit."
            else:
                message = f"Query failed: {exc}"
            self._serve_search(error=message)

    def _run_article_search(self, form: Dict[str, Sequence[str]]) -> Tuple[Sequence[str], Sequence[Sequence[object]]]:
        column_names = _article_columns(self.database_path)
        selected = list(dict.fromkeys(form.get("columns", [])))
        invalid = [name for name in selected if name not in column_names]
        if invalid:
            raise ValueError("Select valid articles columns.")
        if not selected:
            raise ValueError("Select at least one column to search.")

        category_values = _article_category_values(self.database_path, column_names)
        date_columns = _article_date_columns(self.database_path)
        conditions = []
        parameters = []
        for name in selected:
            value = form.get(f"value_{name}", [""])[0]
            if value == "":
                continue
            quoted_name = _quote_identifier(name)
            if name in date_columns:
                operator = form.get(f"operator_{name}", ["="])[0]
                if operator not in {">", "<", "="}:
                    raise ValueError("Choose >, <, or = for date comparisons.")
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError:
                    raise ValueError("Enter a valid calendar date.") from None
                conditions.append(f"date({quoted_name}) {operator} ?")
                parameters.append(value)
            elif name in category_values:
                if value not in category_values[name]:
                    raise ValueError("Choose a listed value for fixed-value columns.")
                conditions.append(f"{quoted_name} = ?")
                parameters.append(value)
            else:
                conditions.append(f"{quoted_name} LIKE ?")
                parameters.append(f"%{value}%")

        if not conditions:
            raise ValueError("Enter a value for at least one selected column.")

        sql = f"SELECT * FROM articles WHERE ({' AND '.join(conditions)}) LIMIT {MAX_SEARCH_RESULTS}"
        return _run_readonly_query(self.database_path, sql, parameters)

    def _send_html(self, title: str, body: str, status: HTTPStatus = HTTPStatus.OK, wide: bool = False):
        body_class = " class='wide'" if wide else ""
        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #1f2937; }}
body.wide {{ max-width: none; margin: 1.25rem 1.5rem; padding: 0; }}
h1 {{ font-size: 1.4rem; margin-bottom: 1rem; }}
h2 {{ margin-top: 2rem; }}
a {{ color: #2563eb; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
th, td {{ text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid #e5e7eb; }}
th {{ background: #f9fafb; font-weight: 600; }}
.nav {{ margin-bottom: 1rem; color: #6b7280; }}
.btn {{ display: inline-block; padding: 0.2rem 0.5rem; font-size: 0.85rem; border: 1px solid #d1d5db; border-radius: 4px; color: #374151; }}
.btn:hover {{ background: #f3f4f6; text-decoration: none; }}
.search-form {{ display: grid; gap: 1rem; }}
.search-columns {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 0.5rem 1rem; }}
.search-column {{ display: grid; grid-template-columns: minmax(120px, 1fr) minmax(120px, 2fr); gap: 0.5rem; align-items: center; }}
.search-column label {{ overflow-wrap: anywhere; }}
.date-filter {{ display: flex; gap: 0.35rem; min-width: 0; }}
.date-filter select {{ flex: 0 0 4.5rem; }}
.date-filter input {{ flex: 1; min-width: 0; }}
input, select, textarea, button {{ font: inherit; padding: 0.4rem; }}
input[type='search'], select {{ width: 100%; min-width: 0; box-sizing: border-box; }}
textarea {{ width: 100%; min-height: 8rem; box-sizing: border-box; font-family: ui-monospace, monospace; }}
.search-form {{ padding: 1rem; background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; }}
.search-form button {{ justify-self: start; padding: 0.55rem 1rem; background: #2563eb; color: white; border: 0; border-radius: 5px; cursor: pointer; }}
.search-form button:hover {{ background: #1d4ed8; }}
button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, summary:focus-visible {{ outline: 2px solid #2563eb; outline-offset: 2px; }}
.error {{ color: #b91c1c; }}
.results {{ max-height: 72vh; overflow: auto; border: 1px solid #d1d5db; border-radius: 8px; }}
.results table {{ width: max-content; min-width: 100%; margin: 0; border-collapse: separate; border-spacing: 0; }}
.results th {{ position: sticky; top: 0; z-index: 1; background: #f3f4f6; box-shadow: 0 1px 0 #d1d5db; }}
.results th, .results td {{ text-align: left; padding: 0.65rem 0.8rem; border-bottom: 1px solid #e5e7eb; vertical-align: top; }}
.results tbody tr:nth-child(even) {{ background: #f9fafb; }}
.results tbody tr:hover {{ background: #eff6ff; }}
.results td {{ max-width: 24rem; overflow-wrap: anywhere; }}
.results details summary {{ display: flex; gap: 0.5rem; align-items: baseline; cursor: pointer; }}
.results .preview {{ min-width: 0; flex: 1; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; color: #374151; }}
.results .expand-action {{ flex: none; color: #2563eb; font-size: 0.85rem; }}
.results .collapse-label {{ display: none; }}
.results details[open] .expand-label {{ display: none; }}
.results details[open] .collapse-label {{ display: inline; color: #4b5563; }}
.results .full-text {{ max-height: 50vh; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; }}
@media (max-width: 640px) {{
    body.wide {{ margin: 1rem; }}
    .search-column {{ grid-template-columns: 1fr; }}
}}
</style>
</head>
<body{body_class}>
{body}
</body>
</html>"""
        encoded = page.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _serve_home(self):
        rows = []
        for name, folder in self.roots.items():
            exists = os.path.exists(folder)
            status = html.escape(folder) if exists else f"{html.escape(folder)} (not created yet)"
            rows.append(
                f"<tr><td><a href='/browse/{urllib.parse.quote(name)}'>{html.escape(name.capitalize())}</a></td>"
                f"<td><code>{status}</code></td></tr>"
            )
        search_link = "<p><a class='btn' href='/search'>Search articles database</a></p>" if self.database_path else ""
        body = (
            "<h1>NewsFeed Files</h1>"
            f"{search_link}"
            "<table><thead><tr><th>Section</th><th>Path</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )
        self._send_html("NewsFeed Files", body)

    def _serve_search(self, results: str = "", error: str = ""):
        if not self.database_path:
            self.send_error(HTTPStatus.NOT_FOUND, "Database search is unavailable")
            return
        try:
            columns = _article_columns(self.database_path)
            categories = _article_category_values(self.database_path, columns)
            date_columns = _article_date_columns(self.database_path)
            fields = []
            for name in columns:
                safe_name = html.escape(name)
                field_id = f"search-{html.escape(name, quote=True)}"
                if name in date_columns:
                    control = (
                        f"<div class='date-filter'><select aria-label='Date comparison for {safe_name}' "
                        f"name='operator_{html.escape(name, quote=True)}'>"
                        "<option value='='>=</option><option value='>'>&gt;</option>"
                        "<option value='<'>&lt;</option></select>"
                        f"<input id='{field_id}' name='value_{html.escape(name, quote=True)}' type='date'></div>"
                    )
                elif name in categories:
                    options = ["<option value=''>Any value</option>"]
                    options.extend(
                        f"<option value='{html.escape(value, quote=True)}'>{html.escape(value)}</option>"
                        for value in categories[name]
                    )
                    control = f"<select id='{field_id}' name='value_{html.escape(name, quote=True)}'>{''.join(options)}</select>"
                else:
                    control = (
                        f"<input id='{field_id}' name='value_{html.escape(name, quote=True)}' "
                        "type='search' placeholder='Pattern (% and _ wildcards)'>"
                    )
                fields.append(
                    f"<div class='search-column'><label><input type='checkbox' name='columns' "
                    f"value='{html.escape(name, quote=True)}'> {safe_name}</label>{control}</div>"
                )
            error_html = f"<p class='error'>{html.escape(error)}</p>" if error else ""
            body = (
                "<div class='nav'><a href='/'>Home</a></div>"
                "<h1>Search articles database</h1>"
                "<p>Search selected articles columns; all entered criteria must match. Text searches contain the entered text; use SQL "
                "wildcards <code>%</code> (any text) and <code>_</code> (one character). "
                "For date fields, choose <code>&gt;</code>, <code>&lt;</code>, or <code>=</code>; "
                "comparisons use the calendar date, including all times on that date for equality. "
                "Results are limited to 100 and each query to 3 seconds.</p>"
                f"{error_html}{results}"
                "<h2>Column search</h2>"
                "<form class='search-form' method='post' action='/search'>"
                "<input type='hidden' name='mode' value='search'>"
                f"<div class='search-columns'>{''.join(fields)}</div>"
                "<button type='submit'>Search</button></form>"
                "<h2>Advanced SQL</h2>"
                "<p>Read-only SQL only; results are limited to 100 rows and 3 seconds.</p>"
                "<form class='search-form' method='post' action='/search'>"
                "<input type='hidden' name='mode' value='advanced'>"
                "<textarea name='sql' required aria-label='Read-only SQL query' "
                "placeholder='SELECT stage, COUNT(*) FROM articles GROUP BY stage'></textarea>"
                "<button type='submit'>Run query</button></form>"
            )
            self._send_html("Search articles database", body, wide=True)
        except sqlite3.Error as exc:
            self._send_html(
                "Search articles database",
                f"<p class='error'>Database search failed: {html.escape(str(exc))}</p>",
                wide=True,
            )

    def _serve_directory(self, section: str, rel_path: str, directory: str):
        clean_rel = urllib.parse.unquote(rel_path).strip("/")
        breadcrumbs = ["<a href='/'>Home</a>", f"<a href='/browse/{urllib.parse.quote(section)}'>{html.escape(section.capitalize())}</a>"]
        if clean_rel:
            acc = []
            for part in clean_rel.split("/"):
                acc.append(part)
                sub = "/".join(urllib.parse.quote(p) for p in acc)
                breadcrumbs.append(f"<a href='/browse/{urllib.parse.quote(section)}/{sub}'>{html.escape(part)}</a>")

        entries = sorted(os.scandir(directory), key=lambda e: (not e.is_dir(), e.name.lower()))
        rows = []
        for entry in entries:
            entry_rel = f"{clean_rel}/{entry.name}" if clean_rel else entry.name
            quoted_rel = "/".join(urllib.parse.quote(p) for p in entry_rel.split("/"))
            stat = entry.stat()
            mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            if entry.is_dir():
                rows.append(
                    f"<tr><td><a href='/browse/{urllib.parse.quote(section)}/{quoted_rel}'>{html.escape(entry.name)}/</a></td>"
                    f"<td>-</td><td>{mtime}</td><td></td></tr>"
                )
            else:
                file_url = f"/file/{urllib.parse.quote(section)}/{quoted_rel}"
                rows.append(
                    f"<tr><td><a href='{file_url}'>{html.escape(entry.name)}</a></td>"
                    f"<td>{_format_size(stat.st_size)}</td><td>{mtime}</td>"
                    f"<td><a class='btn' href='{file_url}?download=1'>Download</a></td></tr>"
                )

        if not rows:
            rows.append("<tr><td colspan='4'>Empty directory</td></tr>")

        body = (
            f"<div class='nav'>{' / '.join(breadcrumbs)}</div>"
            f"<h1>{html.escape(section.capitalize())}</h1>"
            "<table><thead><tr><th>Name</th><th>Size</th><th>Modified</th><th>Action</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )
        self._send_html(f"NewsFeed - {section}", body)

    def _serve_file(self, file_path: str, force_download: bool):
        ext = os.path.splitext(file_path)[1].lower()
        filename = os.path.basename(file_path)
        is_text = ext in TEXT_EXTENSIONS

        if force_download or not is_text:
            mime_type = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
            disposition = f'attachment; filename="{filename}"'
        else:
            mime_type = "text/plain; charset=utf-8"
            disposition = f'inline; filename="{filename}"'

        file_size = os.path.getsize(file_path)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Disposition", disposition)
        self.send_header("Content-Length", str(file_size))
        self.end_headers()

        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                self.wfile.write(chunk)


def start_webui(config) -> Optional[ThreadingHTTPServer]:
    """Starts the WebUI HTTP server in a background daemon thread."""
    if not config.webui_port or config.webui_port <= 0:
        logger.info("[WebUI] Disabled (webui_port <= 0)")
        return None

    roots = {
        "logs": os.path.abspath(config.logs_folder),
        "database": os.path.dirname(os.path.abspath(config.database_path)),
        "stats": os.path.abspath(config.stats_folder),
    }

    handler = partial(WebUIHandler, roots=roots, database_path=os.path.abspath(config.database_path))
    server = ThreadingHTTPServer(("0.0.0.0", config.webui_port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="WebUIThread")
    thread.start()
    logger.info(f"[WebUI] Serving files on http://0.0.0.0:{config.webui_port}")
    return server


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _read_only_authorizer(action: int, arg1: Optional[str], arg2: Optional[str], database: Optional[str], source: Optional[str]) -> int:
    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
    }
    if action in allowed_actions:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and arg1 == "table_info" and arg2 == "articles":
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _run_readonly_query(
    database_path: str,
    sql: str,
    parameters: Sequence[object] = (),
) -> Tuple[Sequence[str], Sequence[Sequence[object]]]:
    path = os.path.abspath(database_path).replace("\\", "/")
    uri = f"file:{urllib.parse.quote(path, safe='/:')}?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=0.1)
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.set_authorizer(_read_only_authorizer)
        deadline = time.monotonic() + MAX_SEARCH_SECONDS
        connection.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
        cursor = connection.execute(sql, parameters)
        columns = [description[0] for description in cursor.description or ()]
        rows = cursor.fetchmany(MAX_SEARCH_RESULTS)
        return columns, rows
    finally:
        connection.close()


def _article_columns(database_path: str) -> Sequence[str]:
    _, rows = _run_readonly_query(database_path, "PRAGMA table_info(articles)")
    return [row[1] for row in rows]


def _article_date_columns(database_path: str) -> set:
    _, rows = _run_readonly_query(database_path, "PRAGMA table_info(articles)")
    return {
        row[1]
        for row in rows
        if (
            "DATE" in row[2].upper()
            or "TIME" in row[2].upper()
            or "date" in row[1].lower()
            or "time" in row[1].lower()
            or row[1].lower().endswith("_at")
        )
    }


def _article_category_values(database_path: str, columns: Sequence[str]) -> Dict[str, Sequence[str]]:
    candidate_columns = []
    for column in columns:
        if column.lower() in {"stage", "status", "state", "type", "category", "language"} or column.endswith("_score"):
            candidate_columns.append(column)
    if not candidate_columns:
        return {}

    subqueries = []
    parameters = []
    for column in candidate_columns:
        quoted = _quote_identifier(column)
        subqueries.append(
            f"SELECT ? AS column_name, CAST(value AS TEXT) AS value "
            f"FROM (SELECT DISTINCT {quoted} AS value FROM articles WHERE {quoted} IS NOT NULL LIMIT {CATEGORY_VALUE_LIMIT + 1})"
        )
        parameters.append(column)
    _, rows = _run_readonly_query(database_path, " UNION ALL ".join(subqueries), parameters)
    values: Dict[str, list] = {}
    for column, value in rows:
        values.setdefault(column, []).append(value)
    return {
        column: sorted(found, key=str.casefold)
        for column, found in values.items()
        if len(found) <= CATEGORY_VALUE_LIMIT
    }


def _render_results(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    if not columns:
        return "<p>Query completed with no result columns.</p>"
    if not rows:
        return "<p>No matching rows.</p>"
    headings = "".join(f"<th>{html.escape(str(column))}</th>" for column in columns)
    body_rows = []
    for row in rows:
        cells = []
        for value in row:
            text = "" if value is None else str(value)
            if len(text) > RESULT_PREVIEW_LENGTH:
                preview = html.escape(text[:RESULT_PREVIEW_LENGTH])
                full_text = html.escape(text)
                cells.append(
                    f"<td><details><summary><span class='preview'>{preview}…</span>"
                    "<span class='expand-action'><span class='expand-label'>Expand</span>"
                    "<span class='collapse-label'>Collapse</span></span></summary>"
                    f"<pre class='full-text'>{full_text}</pre></details></td>"
                )
            else:
                cells.append(f"<td>{html.escape(text)}</td>")
        body_rows.append(f"<tr>{''.join(cells)}</tr>")
    return (
        f"<p>{len(rows)} result(s), maximum {MAX_SEARCH_RESULTS}.</p>"
        f"<div class='results'><table><thead><tr>{headings}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>"
    )
