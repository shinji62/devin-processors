"""Logging configuration for the Devin Auto-Remediation Processor.

This module provides centralized logging setup for the application.
"""

import json
import logging
import os


class ExtraFieldsFormatter(logging.Formatter):
    """Formatter that appends user-supplied extra LogRecord fields."""

    _BASE_RECORD_KEYS = set(logging.makeLogRecord({}).__dict__.keys())

    def format(self, record: logging.LogRecord) -> str:
        message = super().format(record)
        extra = {
            key: value
            for key, value in record.__dict__.items()
            if key not in self._BASE_RECORD_KEYS and value is not None
        }
        if not extra:
            return message
        extra_fields = " ".join(
            f"{key}={json.dumps(value, default=str, ensure_ascii=False)}"
            for key, value in extra.items()
        )
        return f"{message} {extra_fields}"


# Get log level from environment variable, default to INFO
log_level = os.getenv("LOG_LEVEL", "INFO").upper()

handler = logging.StreamHandler()
handler.setFormatter(ExtraFieldsFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))

logger = logging.getLogger("devin-processor")
logger.setLevel(getattr(logging, log_level, logging.INFO))
logger.handlers.clear()
logger.addHandler(handler)
logger.propagate = False

# Log the current log level on startup
logger.info("Logger initialized", extra={"log_level": log_level})
