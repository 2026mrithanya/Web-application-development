"""Stack trace parsing, language detection, and context extraction."""

import re
from typing import Any, Dict, List, Optional


def extract_stack_info(text: str) -> Dict[str, Any]:
    """Extract structured stack trace metadata (frames, root line, file, line, column)."""
    lines = [line.rstrip() for line in text.split("\n") if line.strip()]
    frames: List[Dict[str, Any]] = []
    root_message = lines[-1] if lines else text

    # Python traceback frames: File "path", line N, in func
    py_frame_re = re.compile(
        r'File\s+"([^"]+)",\s*line\s+(\d+)(?:,\s*in\s+(.+))?'
    )
    # JS / Node frames: at func (file:line:col) OR at file:line:col
    js_frame_re = re.compile(
        r'^\s*at\s+(?:([^\s(]+)\s+\(([^):]+):(\d+):(\d+)\)|([^:\s]+):(\d+):(\d+))'
    )
    # Java frames: at pkg.Class.method(File.java:123)
    java_frame_re = re.compile(
        r'^\s*at\s+([A-Za-z0-9_.$]+)\(([^):]+):(\d+)\)'
    )

    is_python_tb = "Traceback (most recent call last):" in text

    for line in lines:
        m = py_frame_re.search(line)
        if m:
            frames.append(
                {
                    "file": m.group(1),
                    "line": int(m.group(2)),
                    "column": None,
                    "function": (m.group(3) or "<module>").strip(),
                }
            )
            continue

        m = java_frame_re.match(line)
        if m:
            frames.append(
                {
                    "file": m.group(2),
                    "line": int(m.group(3)),
                    "column": None,
                    "function": m.group(1),
                }
            )
            continue

        m = js_frame_re.match(line)
        if m:
            if m.group(1):
                frames.append(
                    {
                        "file": m.group(2),
                        "line": int(m.group(3)),
                        "column": int(m.group(4)),
                        "function": m.group(1),
                    }
                )
            else:
                frames.append(
                    {
                        "file": m.group(5),
                        "line": int(m.group(6)),
                        "column": int(m.group(7)),
                        "function": "<anonymous>",
                    }
                )

    if is_python_tb:
        # In Python tracebacks the last line holds the exception message
        root_message = lines[-1]
    elif frames:
        # In JS / Java the first non-frame line usually holds the message
        for line in lines:
            if not js_frame_re.match(line) and not java_frame_re.match(line):
                root_message = line
                break

    primary_frame: Optional[Dict[str, Any]] = None
    if frames:
        # Python reports innermost frame last; JS/Java report innermost frame first
        primary_frame = frames[-1] if is_python_tb else frames[0]

    return {
        "has_stack_trace": len(frames) > 0,
        "frame_count": len(frames),
        "primary_frame": primary_frame,
        "frames": frames[:6],
        "root_message": root_message.strip(),
        "line_count": len(lines),
    }


def extract_context_chips(text: str, stack_info: Dict[str, Any]) -> List[Dict[str, str]]:
    """Extract helpful tokens (status code, file/line, port, URL, quoted identifier)."""
    chips: List[Dict[str, str]] = []
    seen = set()

    def add(label: str, value: str) -> None:
        key = (label, value)
        if value and key not in seen and len(chips) < 6:
            seen.add(key)
            chips.append({"label": label, "value": value})

    frame = stack_info.get("primary_frame")
    if frame:
        loc = f"{frame['file']}:{frame['line']}"
        if frame.get("column"):
            loc += f":{frame['column']}"
        add("Location", loc)

    http_m = re.search(r"\b(400|401|403|404|405|408|409|413|422|429|500|502|503|504)\b", text)
    if http_m:
        add("HTTP Status", http_m.group(1))

    port_m = re.search(r"(?:localhost|127\.0\.0\.1|:::|0\.0\.0\.0):(\d{2,5})", text)
    if port_m:
        add("Port", port_m.group(1))

    url_m = re.search(r"https?://[^\s'\")>]+", text)
    if url_m:
        url = url_m.group(0)
        if len(url) > 48:
            url = url[:45] + "..."
        add("URL", url)

    quoted_m = re.findall(r"['\"]([A-Za-z0-9_./:@-]{2,40})['\"]", text)
    for token in quoted_m[:2]:
        if not token.startswith("http"):
            add("Identifier", token)

    return chips


def detect_language(text: str) -> Optional[str]:
    """Heuristically guess the language/category from an error message."""
    lower = text.lower()
    checks = [
        ("docker", ["docker daemon", "docker.sock", "dockerfile", "container"]),
        ("git", ["fatal: not a git", "failed to push some refs", "merge conflict", "non-fast-forward", "publickey", "detached head", "git@github"]),
        ("sql", ["unique constraint", "sql syntax", "no such table", "relation ", "foreign key", "sqlite3", "psycopg", "mysql"]),
        ("node", ["eaddrinuse", "npm err!", "err_module_not_found", "cannot find module", "node:internal"]),
        ("python", ["traceback (most recent call last)", "modulenotfounderror", "indentationerror", "keyerror:", "indexerror:", "nameerror:", "valueerror:", "zerodivisionerror", "filenotfounderror", "attributeerror:", "permissionerror:"]),
        ("java", ["java.lang.", "nullpointerexception", "segmentation fault", "sigsegv", "classnotfoundexception"]),
        ("html_css", ["mixed content", "quotaexceedederror", "domexception", "resizeobserver"]),
        ("http", ["http 4", "http 5", "bad request", "unauthorized", "forbidden", "not found", "too many requests", "internal server error", "bad gateway", "service unavailable", "gateway timeout"]),
        ("javascript", ["typeerror:", "referenceerror:", "syntaxerror:", "rangeerror:", "cors policy", "access-control-allow-origin", "unexpected token", ".jsx:", ".tsx:"]),
        ("system", ["econnrefused", "err_connection_refused", "eacces", "certificate_verify_failed", "ssl", "connection refused"]),
    ]
    for category, signals in checks:
        if any(sig in lower for sig in signals):
            return category
    return None
