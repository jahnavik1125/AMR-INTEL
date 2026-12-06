"""
AMR-INTEL Structured Logging with Automatic API Key & Database Credential Redaction
"""

from __future__ import annotations

import logging
import re

from backend.app.core.config import get_settings

API_KEY_PATTERN = re.compile(r"(AIza[0-9A-Za-z\-_]{20,})")
# Matches credentials embedded in connection URIs such as mongodb+srv://user:pass@host
URI_CREDENTIAL_PATTERN = re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://)([^:@/\s]+):([^@/\s]+)@")


def redact_uri_credentials(value: str | None) -> str | None:
    """Scrub username:password@ from connection URIs while preserving scheme and host."""
    if value is None:
        return None
    return URI_CREDENTIAL_PATTERN.sub(r"\1***:***@", value)


def redact_sensitive_text(text: str) -> str:
    """Scrub Gemini API keys and URI credentials from arbitrary text or log lines."""
    settings = get_settings()
    secret = settings.gemini_api_key.get_secret_value().strip()
    redacted = text
    if secret and len(secret) >= 8 and secret in redacted:
        redacted = redacted.replace(secret, "[REDACTED_API_KEY]")
    redacted = API_KEY_PATTERN.sub("[REDACTED_API_KEY]", redacted)
    redacted = URI_CREDENTIAL_PATTERN.sub(r"\1***:***@", redacted)
    return redacted


class SecretRedactingFilter(logging.Filter):
    """Scrub GEMINI_API_KEY, Google API tokens, and DB URI credentials from every log entry."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_sensitive_text(record.getMessage())
        record.args = ()
        return True


def configure_logging() -> logging.Logger:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger = logging.getLogger("amr_intel")
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactingFilter())
        logger.addHandler(handler)
    return logger
