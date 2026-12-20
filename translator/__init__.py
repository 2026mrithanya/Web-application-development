"""ErrPlain - Error Message Translator core package."""

from .engine import ErrorTranslatorEngine
from .patterns import ERROR_PATTERNS, CATEGORIES
from .validator import ValidationError, validate_translate_request

__all__ = [
    "ErrorTranslatorEngine",
    "ERROR_PATTERNS",
    "CATEGORIES",
    "ValidationError",
    "validate_translate_request",
]
