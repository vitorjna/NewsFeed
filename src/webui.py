import html
import mimetypes
import os
import threading
import urllib.parse
from datetime import datetime
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional
from .utils import setup_logger

logger = setup_logger("WebUI")

TEXT_EXTENSIONS = {".log", ".txt", ".yaml", ".yml", ".json", ".csv", ".md", ".conf", ".ini", ".py", ".sh"}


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
    def __init__(self, *args, roots: Dict[str, str], **kwargs):
        self.roots = roots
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

    def _send_html(self, title: str, body: str, status: HTTPStatus = HTTPStatus.OK):
        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #1f2937; }}
h1 {{ font-size: 1.4rem; margin-bottom: 1rem; }}
a {{ color: #2563eb; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
th, td {{ text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid #e5e7eb; }}
th {{ background: #f9fafb; font-weight: 600; }}
.nav {{ margin-bottom: 1rem; color: #6b7280; }}
.btn {{ display: inline-block; padding: 0.2rem 0.5rem; font-size: 0.85rem; border: 1px solid #d1d5db; border-radius: 4px; color: #374151; }}
.btn:hover {{ background: #f3f4f6; text-decoration: none; }}
</style>
</head>
<body>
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
        body = (
            "<h1>NewsFeed Files</h1>"
            "<table><thead><tr><th>Section</th><th>Path</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )
        self._send_html("NewsFeed Files", body)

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


def start_webui(config, config_path: str = "config/config.yaml") -> Optional[ThreadingHTTPServer]:
    """Starts the WebUI HTTP server in a background daemon thread."""
    if not config.webui_port or config.webui_port <= 0:
        logger.info("[WebUI] Disabled (webui_port <= 0)")
        return None

    roots = {
        "logs": os.path.abspath(config.logs_folder),
        "config": os.path.dirname(os.path.abspath(config_path)),
        "database": os.path.dirname(os.path.abspath(config.database_path)),
        "stats": os.path.abspath(config.stats_folder),
    }

    handler = partial(WebUIHandler, roots=roots)
    server = ThreadingHTTPServer(("0.0.0.0", config.webui_port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="WebUIThread")
    thread.start()
    logger.info(f"[WebUI] Serving files on http://0.0.0.0:{config.webui_port}")
    return server
