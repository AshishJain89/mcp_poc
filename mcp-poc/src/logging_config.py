"""
Centralized logging configuration.
Location: mcp-poc/src/logging_config.py
"""

import logging, logging.config, sys
from src.config import settings


def setup_logging():
    """Configure structured logging for the application."""
    log_level = settings.LOG_LEVEL.upper() if settings.LOG_LEVEL else "INFO"

    logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "format": "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
            "json": {
                "format": (
                    '{"time": "%(asctime)s", "level": "%(levelname)s", '
                    '"logger": "%(name)s", "message": "%(message)s"}'
                ),
                "datefmt": "%Y-%m-%dT%H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": log_level,
                "formatter": "default",
                "stream": sys.stdout,
            }
        },
        "root": {"handlers": ["console"], "level": log_level},
    }

    logging.config.dictConfig(logging_config)

    # Reduce verbosity of noisy libraries
    logging.getLogger("httpx").setLevel("WARNING")
    logging.getLogger("uvicorn").setLevel("INFO")
    logging.getLogger("uvicorn.error").setLevel("INFO")
    logging.getLogger("uvicorn.access").setLevel("WARNING")

    logging.info("Logging configured with level %s", log_level)
