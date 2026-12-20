"""ErrPlain — Error Message Translator web server and REST API.

Zero-dependency Python 3 server built on the standard library.
Run locally with: python app.py
"""

from __future__ import annotations

import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import parse_qs, urlparse

from translator import (
    CATEGORIES,
    ERROR_PATTERNS,
    ErrorTranslatorEngine,
    ValidationError,
    validate_translate_request,
)
from translator.patterns import SAMPLE_ERRORS

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MAX_BODY_BYTES = 64 * 1024  # 64 KB safety limit
APP_VERSION = "1.0.0"


def load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from a local .env file without overriding existing env vars."""
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


load_dotenv(BASE_DIR / ".env")
ENGINE = ErrorTranslatorEngine()


class ErrPlainHandler(BaseHTTPRequestHandler):
    """Handles REST API routes and serves the static SPA frontend."""

    server_version = f"ErrPlain/{APP_VERSION}"

    def log_message(self, format: str, *args: Any) -> None:
        if os.getenv("DEBUG", "false").lower() in {"1", "true", "yes"}:
            super().log_message(format, *args)

    def _set_common_headers(self, content_type: str, length: int) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._set_common_headers("application/json; charset=utf-8", len(body))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Any:
        raw_len = self.headers.get("Content-Length")
        if not raw_len:
            raise ValidationError("Missing request body.", field="body")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.", field="body") from exc
        if length <= 0:
            raise ValidationError("Request body cannot be empty.", field="body")
        if length > MAX_BODY_BYTES:
            raise _PayloadTooLargeError("Request payload exceeds the 64 KB limit.")

        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Invalid JSON format in request body.", field="body") from exc

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "app": "ErrPlain — Error Message Translator",
                    "version": APP_VERSION,
                    "pattern_count": len(ERROR_PATTERNS),
                    "category_count": len(CATEGORIES),
                    "ai_configured": ENGINE.ai_configured,
                    "ai_provider": ENGINE.ai_provider,
                },
            )
            return

        if path == "/api/samples":
            self._send_json(
                HTTPStatus.OK,
                {"categories": CATEGORIES, "samples": SAMPLE_ERRORS},
            )
            return

        if path == "/api/errors":
            query = parse_qs(parsed.query)
            q = (query.get("q", [""])[0] or "").strip().lower()
            category = (query.get("category", ["all"])[0] or "all").strip().lower()
            severity = (query.get("severity", ["all"])[0] or "all").strip().lower()

            results = []
            for p in ERROR_PATTERNS:
                if category != "all" and p["category"] != category:
                    continue
                if severity != "all" and p["severity"] != severity:
                    continue
                if q:
                    haystack = " ".join(
                        [
                            p["title"],
                            p["error_type"],
                            p["sample"],
                            p["summary"]["beginner"],
                            " ".join(p.get("keywords", [])),
                        ]
                    ).lower()
                    if q not in haystack:
                        continue
                results.append(
                    {
                        "id": p["id"],
                        "title": p["title"],
                        "category": p["category"],
                        "severity": p["severity"],
                        "error_type": p["error_type"],
                        "sample": p["sample"],
                        "summary": p["summary"]["beginner"],
                    }
                )

            self._send_json(
                HTTPStatus.OK,
                {"total": len(results), "items": results, "categories": CATEGORIES},
            )
            return

        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/translate":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
            return

        try:
            max_len = int(os.getenv("MAX_ERROR_LENGTH", "10000") or "10000")
            payload = self._read_json_body()
            req = validate_translate_request(payload, max_length=max_len)
            result = ENGINE.translate(
                error_text=req["error"],
                audience=req["audience"],
                language=req["language"],
                use_ai=req["use_ai"],
            )
            self._send_json(HTTPStatus.OK, result)
        except _PayloadTooLargeError as exc:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
        except ValidationError as exc:
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"error": exc.message, "field": exc.field}
            )
        except Exception:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "An unexpected error occurred while translating the message."},
            )

    def _serve_static(self, raw_path: str) -> None:
        rel_path = "index.html" if raw_path in {"/", ""} else raw_path.lstrip("/")
        candidate = (STATIC_DIR / rel_path).resolve()

        # Prevent directory traversal outside STATIC_DIR
        try:
            candidate.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden path."})
            return

        if not candidate.is_file():
            # SPA fallback only for extensionless client routes
            if "." not in Path(rel_path).name:
                candidate = (STATIC_DIR / "index.html").resolve()
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "File not found."})
                return

        mime_type, _ = mimetypes.guess_type(str(candidate))
        content_type = mime_type or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {
            "application/javascript",
            "application/json",
            "image/svg+xml",
        }:
            content_type += "; charset=utf-8"

        try:
            data = candidate.read_bytes()
        except OSError:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Unable to read asset."})
            return

        self.send_response(HTTPStatus.OK)
        self._set_common_headers(content_type, len(data))
        self.send_header("Cache-Control", "no-cache" if candidate.name == "index.html" else "max-age=300")
        self.end_headers()
        self.wfile.write(data)


class _PayloadTooLargeError(Exception):
    """Raised when an incoming HTTP body exceeds MAX_BODY_BYTES."""


def create_server(host: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer instance."""
    bind_host = host or os.getenv("HOST", "127.0.0.1")
    bind_port = port if port is not None else int(os.getenv("PORT", "8000"))
    return ThreadingHTTPServer((bind_host, bind_port), ErrPlainHandler)


def main() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    server = create_server(host, port)
    print(f"ErrPlain server running at http://{host}:{port}")
    print(f"Loaded {len(ERROR_PATTERNS)} error patterns across {len(CATEGORIES)} categories.")
    print(f"AI enhancement: {ENGINE.ai_provider if ENGINE.ai_configured else 'disabled (offline mode)'}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ErrPlain server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
