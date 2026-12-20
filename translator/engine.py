"""Core Error Message Translator engine with optional env-configured AI fallback."""

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .parser import detect_language, extract_context_chips, extract_stack_info
from .patterns import CATEGORY_MAP, ERROR_PATTERNS


def _safe_format(template: str, groups: Tuple[Optional[str], ...]) -> str:
    """Safely substitute {group1}, {group2}, and {detail} placeholders."""
    g1 = (groups[0] or "that value").strip() if len(groups) >= 1 else "that value"
    g2 = (groups[1] or "that property").strip() if len(groups) >= 2 else "that property"
    g3 = (groups[2] or "").strip() if len(groups) >= 3 else ""
    detail = next((g.strip() for g in reversed(groups) if g and g.strip()), g1)
    return (
        template.replace("{group1}", g1)
        .replace("{group2}", g2)
        .replace("{group3}", g3)
        .replace("{detail}", detail)
    )


class ErrorTranslatorEngine:
    """Matches error messages against curated patterns with optional AI fallback."""

    def __init__(self, patterns: Optional[List[Dict[str, Any]]] = None) -> None:
        self.patterns = patterns if patterns is not None else ERROR_PATTERNS
        self._compiled: List[Tuple[Dict[str, Any], re.Pattern[str]]] = [
            (p, re.compile(p["regex"], re.IGNORECASE | re.DOTALL))
            for p in self.patterns
        ]

    @property
    def ai_provider(self) -> str:
        provider = os.getenv("AI_PROVIDER", "none").strip().lower()
        if provider == "gemini" and os.getenv("GEMINI_API_KEY", "").strip():
            return "gemini"
        if provider == "openai" and os.getenv("OPENAI_API_KEY", "").strip():
            return "openai"
        return "none"

    @property
    def ai_configured(self) -> bool:
        return self.ai_provider != "none"

    def translate(
        self,
        error_text: str,
        audience: str = "beginner",
        language: str = "auto",
        use_ai: bool = False,
    ) -> Dict[str, Any]:
        """Translate a raw error message into structured, plain-English guidance."""
        stack_info = extract_stack_info(error_text)
        chips = extract_context_chips(error_text, stack_info)
        detected_lang = detect_language(error_text) if language == "auto" else language

        best_pattern, match_groups, confidence, match_mode = self._find_best_match(
            error_text,
            stack_info["root_message"],
            language if language != "auto" else None,
            detected_lang,
        )

        if best_pattern is not None and confidence >= 0.45:
            return self._build_pattern_response(
                pattern=best_pattern,
                groups=match_groups,
                confidence=confidence,
                match_mode=match_mode,
                audience=audience,
                stack_info=stack_info,
                chips=chips,
            )

        # Optional AI enhancement if explicitly enabled and configured via env vars
        if use_ai and self.ai_configured:
            ai_result = self._try_ai_translation(
                error_text=error_text,
                audience=audience,
                language=detected_lang or "unknown",
                stack_info=stack_info,
                chips=chips,
            )
            if ai_result is not None:
                return ai_result

        # Graceful intelligent fallback for unknown / custom errors
        return self._build_fallback_response(
            error_text=error_text,
            audience=audience,
            detected_lang=detected_lang,
            stack_info=stack_info,
            chips=chips,
            ai_requested_unavailable=(use_ai and not self.ai_configured),
        )

    def _find_best_match(
        self,
        full_text: str,
        root_message: str,
        forced_lang: Optional[str],
        detected_lang: Optional[str],
    ) -> Tuple[Optional[Dict[str, Any]], Tuple[Optional[str], ...], float, str]:
        best_score = 0.0
        best_pattern: Optional[Dict[str, Any]] = None
        best_groups: Tuple[Optional[str], ...] = ()
        best_mode = "none"

        lower_full = full_text.lower()

        for pattern, regex in self._compiled:
            cat = pattern["category"]
            if forced_lang and cat != forced_lang:
                continue

            # 1) Regex match (check root message first, then full text)
            m = regex.search(root_message) or regex.search(full_text)
            if m:
                score = 0.88
                if detected_lang and cat == detected_lang:
                    score += 0.09
                # Prefer more specific matches (longer match text)
                specificity = min(len(m.group(0)) / 120.0, 0.03)
                score = min(score + specificity, 0.99)
                if score > best_score:
                    best_score = score
                    best_pattern = pattern
                    best_groups = m.groups()
                    best_mode = "pattern"
                continue

            # 2) Keyword similarity fallback
            keywords = pattern.get("keywords", [])
            if keywords:
                hits = sum(1 for kw in keywords if kw.lower() in lower_full)
                if hits > 0:
                    ratio = hits / len(keywords)
                    score = 0.35 + (ratio * 0.40)
                    if detected_lang and cat == detected_lang:
                        score += 0.12
                    if hits == 1 and len(keywords) > 2:
                        score -= 0.10
                    score = min(score, 0.82)
                    if score > best_score:
                        best_score = score
                        best_pattern = pattern
                        best_groups = ()
                        best_mode = "keyword"

        return best_pattern, best_groups, round(best_score, 2), best_mode

    def _build_pattern_response(
        self,
        pattern: Dict[str, Any],
        groups: Tuple[Optional[str], ...],
        confidence: float,
        match_mode: str,
        audience: str,
        stack_info: Dict[str, Any],
        chips: List[Dict[str, str]],
    ) -> Dict[str, Any]:
        cat_info = CATEGORY_MAP.get(
            pattern["category"], {"id": pattern["category"], "label": pattern["category"], "color": "#64748b"}
        )
        example = pattern.get("example", {})
        formatted_example = None
        if example:
            formatted_example = {
                "language": example.get("language", "text"),
                "before": _safe_format(example.get("before", ""), groups),
                "after": _safe_format(example.get("after", ""), groups),
                "caption": _safe_format(example.get("caption", ""), groups),
            }

        return {
            "source": "library",
            "match_mode": match_mode,
            "confidence": confidence,
            "pattern_id": pattern["id"],
            "title": pattern["title"],
            "error_type": pattern["error_type"],
            "category": cat_info,
            "severity": pattern["severity"],
            "audience": audience,
            "summary": _safe_format(pattern["summary"][audience], groups),
            "explanation": _safe_format(pattern["explanation"][audience], groups),
            "causes": [_safe_format(c, groups) for c in pattern.get("causes", [])],
            "steps": [_safe_format(s, groups) for s in pattern.get("steps", [])],
            "example": formatted_example,
            "tip": _safe_format(pattern.get("tip", ""), groups),
            "docs_query": pattern.get("docs_query", pattern["title"]),
            "stack": stack_info,
            "context_chips": chips,
            "notice": None,
        }

    def _build_fallback_response(
        self,
        error_text: str,
        audience: str,
        detected_lang: Optional[str],
        stack_info: Dict[str, Any],
        chips: List[Dict[str, str]],
        ai_requested_unavailable: bool = False,
    ) -> Dict[str, Any]:
        root = stack_info["root_message"]
        type_match = re.match(r"^\s*([A-Za-z][A-Za-z0-9_.]*(?:Error|Exception|Fault|Failure))[:\s]", root)
        inferred_type = type_match.group(1) if type_match else "Runtime / Custom Error"

        cat_id = detected_lang or "system"
        cat_info = CATEGORY_MAP.get(
            cat_id, {"id": "system", "label": "General / Custom", "color": "#64748b"}
        )
        frame = stack_info.get("primary_frame")
        location_hint = (
            f" Check `{frame['file']}` around line {frame['line']}."
            if frame
            else ""
        )

        short_root = root if len(root) <= 140 else root[:137] + "..."

        summary_map = {
            "beginner": f"This looks like a **{inferred_type}** message that isn't in our offline dictionary yet, so here is a structured breakdown to help you solve it quickly.{location_hint}",
            "developer": f"Unmatched `{inferred_type}` ({cat_info['label']}). Root line extracted: `{short_root}`.{location_hint}",
            "tldr": f"Start at `{short_root}`{location_hint} Search the exact error type without project-specific file paths.",
        }
        explanation_map = {
            "beginner": "Even unfamiliar error messages follow a pattern: the **error type** tells you *what category* went wrong, the **message** explains *what broke*, and the **stack trace** points to the exact file and line number where it happened.",
            "developer": "No high-confidence rule matched in the curated library. We parsed the root exception line, inferred category metadata, and extracted any file/line/status/port tokens so you can isolate the failure fast.",
            "tldr": "Read the last line of a Python traceback (or first line of a JS/Java trace), jump to the first file inside *your* codebase, and verify inputs/types there.",
        }

        causes = [
            f"A project-specific or library-specific `{inferred_type}` triggered at runtime.",
            "An unexpected input value, missing environment variable, or mismatched configuration.",
            "A version difference or syntax issue in the dependency throwing the error.",
        ]
        steps = [
            f"Focus on the root message: `{short_root}`.",
            "Jump to the topmost file in the stack trace that belongs to **your project** (skip library internals)."
            if stack_info["has_stack_trace"]
            else "Temporarily add a log/print statement right before the failing operation to inspect actual values.",
            "Verify spelling, data types, and whether required values/env vars are defined.",
            "Search the error type + key phrase (remove your personal file paths, IDs, or URLs).",
        ]

        notice = None
        if ai_requested_unavailable:
            notice = (
                "AI fallback is not configured on this server yet. "
                "Set `AI_PROVIDER` and `GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env` to enable live AI explanations for custom errors."
            )

        return {
            "source": "analyzer",
            "match_mode": "heuristic",
            "confidence": 0.35,
            "pattern_id": None,
            "title": inferred_type,
            "error_type": inferred_type,
            "category": cat_info,
            "severity": "error",
            "audience": audience,
            "summary": summary_map[audience],
            "explanation": explanation_map[audience],
            "causes": causes,
            "steps": steps,
            "example": None,
            "tip": "When searching online, wrap the exact generic phrase in quotes and strip out local folder paths or secret tokens.",
            "docs_query": f"{cat_info['label']} {inferred_type} {short_root[:60]}".strip(),
            "stack": stack_info,
            "context_chips": chips,
            "notice": notice,
        }

    def _try_ai_translation(
        self,
        error_text: str,
        audience: str,
        language: str,
        stack_info: Dict[str, Any],
        chips: List[Dict[str, str]],
    ) -> Optional[Dict[str, Any]]:
        """Call optional Gemini or OpenAI API configured via environment variables."""
        provider = self.ai_provider
        timeout = int(os.getenv("AI_TIMEOUT_SECONDS", "12") or "12")
        prompt = (
            "You are an expert debugging tutor. Translate the following error message "
            f"for a '{audience}' audience (detected category: {language}).\n"
            "Return ONLY valid JSON with keys: "
            '{"title": str, "error_type": str, "severity": "critical|error|warning|info", '
            '"summary": str, "explanation": str, "causes": [str], "steps": [str], "tip": str, "docs_query": str}.\n\n'
            f"Error message:\n{error_text[:4000]}"
        )

        try:
            if provider == "gemini":
                api_key = os.getenv("GEMINI_API_KEY", "").strip()
                model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent?key={api_key}"
                )
                body = json.dumps(
                    {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    url, data=body, headers={"Content-Type": "application/json"}, method="POST"
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            elif provider == "openai":
                api_key = os.getenv("OPENAI_API_KEY", "").strip()
                model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
                url = "https://api.openai.com/v1/chat/completions"
                body = json.dumps(
                    {
                        "model": model,
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "user", "content": prompt}],
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=body,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {api_key}",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                raw_text = data["choices"][0]["message"]["content"]
            else:
                return None

            parsed = json.loads(raw_text)
            cat_info = CATEGORY_MAP.get(
                language, {"id": "system", "label": "AI Assisted", "color": "#6366f1"}
            )
            severity = str(parsed.get("severity", "error")).lower()
            if severity not in {"critical", "error", "warning", "info"}:
                severity = "error"

            return {
                "source": f"ai:{provider}",
                "match_mode": "ai",
                "confidence": 0.90,
                "pattern_id": None,
                "title": str(parsed.get("title", "AI Error Translation")),
                "error_type": str(parsed.get("error_type", "Error")),
                "category": cat_info,
                "severity": severity,
                "audience": audience,
                "summary": str(parsed.get("summary", "")),
                "explanation": str(parsed.get("explanation", "")),
                "causes": [str(x) for x in parsed.get("causes", [])][:5],
                "steps": [str(x) for x in parsed.get("steps", [])][:6],
                "example": None,
                "tip": str(parsed.get("tip", "")),
                "docs_query": str(parsed.get("docs_query", parsed.get("title", ""))),
                "stack": stack_info,
                "context_chips": chips,
                "notice": f"Generated with optional {provider.upper()} AI enhancement.",
            }
        except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError, ValueError):
            return None
