# ErrPlain — Error Message Translator

**ErrPlain** is a clean, full-stack web application that translates cryptic programming, browser, HTTP, Git, SQL, Node.js, Java/C, Docker, and system error messages into **plain, human-friendly English** — complete with root cause breakdowns, parsed stack traces, step-by-step fixes, and before/after code examples.

Built with a **zero-dependency Python 3 REST API** and a **modern responsive HTML/CSS/ES6 frontend** (dark & light themes), it runs immediately out of the box with no heavy build step or external installs required.

---

## Features

- **Instant Error Translation** — Curated pattern & heuristic engine covering **10 categories** (JavaScript/TS, Python, HTTP & APIs, Git & GitHub, SQL & Databases, Node.js/npm, Browser & Web, Java/C/C++, Docker, and System/Network).
- **3 Audience Modes** — Switch instantly between **Plain English (Beginner)**, **Developer (Technical)**, and **Quick Fix (TL;DR)**.
- **Smart Stack Trace Parser** — Automatically parses Python tracebacks, JS/Node stack traces, and Java stack frames to highlight the exact file, line, column, and function.
- **Context Chip Extraction** — Pulls out HTTP status codes, port numbers, URLs, file locations, and quoted identifiers right from the pasted message.
- **Before & After Code Fixes** — Side-by-side problem vs. fix snippets with one-click copy.
- **Searchable Error Dictionary** — Browse and filter all built-in error patterns by keyword, category, and severity.
- **History, Bookmarks & Export** — Saves recent translations in `localStorage`, lets you star favorites, copy formatted **Markdown reports**, and export your debugging log as JSON.
- **Optional AI Enhancement** — Gracefully runs 100% offline by default, or enables live AI fallback for unknown/custom errors when configured with `GEMINI_API_KEY` or `OPENAI_API_KEY` via environment variables.
- **Input Validation & Security** — Server-side & client-side validation, 64 KB payload cap, safe path-traversal-guarded static serving, XSS-safe rendering, and security headers.
- **Responsive Dark/Light UI** — Works smoothly on desktop, tablet, and mobile with keyboard shortcuts (`Ctrl/Cmd + Enter` to translate, `Esc` to clear).

---

## Project Structure

```text
Web-Application-Development/
├── app.py                  # Threaded HTTP server & REST API (zero external deps)
├── translator/
│   ├── __init__.py
│   ├── patterns.py         # Curated error rules, categories, and sample errors
│   ├── parser.py           # Stack trace parser, language detector, token extractor
│   ├── engine.py           # Translation engine + optional env-configured AI fallback
│   └── validator.py        # Request validation & sanitization
├── static/
│   ├── index.html          # Semantic SPA layout
│   ├── styles.css          # Responsive dark/light theme design system
│   ├── app.js              # Frontend state, API calls, dictionary, history & exports
│   └── favicon.svg         # App icon
├── tests/
│   └── test_translator.py  # Unit & live HTTP integration tests
├── .env.example            # Placeholder environment variables
├── .gitignore              # Excludes secrets, caches, logs, OS & build files
├── requirements.txt        # Dependency note (stdlib only)
└── README.md
```

---

## Getting Started

### Prerequisites
- **Python 3.9+** (tested on Python 3.14)
- No `pip install` or Node.js build required!

### 1. Clone the repository
```bash
git clone https://github.com/2026mrithanya/Web-application-development.git
cd Web-application-development
```

### 2. Configure environment variables (optional)
Copy `.env.example` to `.env` if you want to customize the host/port or enable optional AI fallback:

```bash
# macOS / Linux
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

### 3. Run the server
```bash
python app.py
```

Open your browser at **http://127.0.0.1:8000**.

---

## Environment Variables

All configuration is read from process environment variables or an optional local `.env` file (never commit `.env`):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `HOST` | `127.0.0.1` | Host interface to bind the server to |
| `PORT` | `8000` | Port to listen on |
| `DEBUG` | `false` | Set `true` to log HTTP requests to stdout |
| `MAX_ERROR_LENGTH` | `10000` | Maximum allowed characters per error message |
| `AI_PROVIDER` | `none` | Optional AI fallback: `none`, `gemini`, or `openai` |
| `GEMINI_API_KEY` | *(blank)* | Google Gemini API key (only used when `AI_PROVIDER=gemini`) |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model name |
| `OPENAI_API_KEY` | *(blank)* | OpenAI API key (only used when `AI_PROVIDER=openai`) |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `AI_TIMEOUT_SECONDS` | `12` | HTTP timeout for optional AI requests |

---

## REST API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Server health, loaded rule count, and AI status |
| `GET` | `/api/samples` | Categories and one-click sample error messages |
| `GET` | `/api/errors?q=&category=&severity=` | Search and filter the built-in error dictionary |
| `POST` | `/api/translate` | Translate an error message (`{ error, audience, language, use_ai }`) |

Example request:
```bash
curl -X POST http://127.0.0.1:8000/api/translate \
  -H "Content-Type: application/json" \
  -d '{"error": "ModuleNotFoundError: No module named '\''requests'\''", "audience": "beginner"}'
```

---

## Running Tests

Run the full unit and live HTTP integration test suite:
```bash
python -m unittest discover -s tests -v
```

---

## Security Notes

- Never hardcode API keys or tokens in source files, `README.md`, or Git remote URLs.
- `.gitignore` excludes `.env`, `.env.local`, logs, caches, virtual environments, `node_modules/`, and OS metadata files.
- All user-supplied error text is escaped before rendering in the browser to prevent XSS.
- Optional AI API keys remain strictly server-side and are never exposed to the client.
