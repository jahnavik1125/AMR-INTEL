"""
AMR-INTEL Structured Logging with Automatic API Key Redaction
"""

from __future__ import annotations

import logging
import re

from backend.app.core.config import get_settings

API_KEY_PATTERN = re.compile(r"(AIza[0-9A-Za-z\-_]{20,})")


class SecretRedactingFilter(logging.Filter):
    """Scrub GEMINI_API_KEY and Google API key tokens from every log entry."""

    def filter(self, record: logging.LogRecord) -> bool:
        settings = get_settings()
        secret = settings.gemini_api_key.get_secret_value().strip()
        msg = record.getMessage()
        if secret and len(secret) >= 8 and secret in msg:
            msg = msg.replace(secret, "[REDACTED_API_KEY]")
        msg = API_KEY_PATTERN.sub("[REDACTED_API_KEY]", msg)
        record.msg = msg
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
