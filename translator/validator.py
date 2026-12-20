"""Input validation and sanitization helpers for the API."""

from typing import Any, Dict

ALLOWED_AUDIENCES = {"beginner", "developer", "tldr"}
ALLOWED_LANGUAGES = {
    "auto",
    "javascript",
    "python",
    "http",
    "git",
    "sql",
    "html_css",
    "node",
    "system",
    "java",
    "docker",
}


class ValidationError(ValueError):
    """Raised when an API payload fails validation."""

    def __init__(self, message: str, field: str = "input") -> None:
        super().__init__(message)
        self.message = message
        self.field = field


def validate_translate_request(
    payload: Any, max_length: int = 10000
) -> Dict[str, Any]:
    """Validate and normalize a translation request payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.", field="body")

    raw_error = payload.get("error", "")
    if not isinstance(raw_error, str):
        raise ValidationError("Error message must be a text string.", field="error")

    cleaned_error = raw_error.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned_error:
        raise ValidationError(
            "Please paste an error message to translate.", field="error"
        )

    if len(cleaned_error) < 3:
        raise ValidationError(
            "Error message is too short. Please include more context (at least 3 characters).",
            field="error",
        )

    if len(cleaned_error) > max_length:
        raise ValidationError(
            f"Error message exceeds the maximum length of {max_length:,} characters.",
            field="error",
        )

    audience = payload.get("audience", "beginner")
    if not isinstance(audience, str):
        audience = "beginner"
    audience = audience.strip().lower()
    if audience not in ALLOWED_AUDIENCES:
        raise ValidationError(
            f"Unsupported audience mode '{audience}'. Choose from: beginner, developer, tldr.",
            field="audience",
        )

    language = payload.get("language", "auto")
    if not isinstance(language, str):
        language = "auto"
    language = language.strip().lower()
    if language not in ALLOWED_LANGUAGES:
        raise ValidationError(
            f"Unsupported language filter '{language}'.", field="language"
        )

    use_ai = payload.get("use_ai", False)
    if not isinstance(use_ai, bool):
        use_ai = str(use_ai).strip().lower() in {"1", "true", "yes"}

    return {
        "error": cleaned_error,
        "audience": audience,
        "language": language,
        "use_ai": use_ai,
    }
