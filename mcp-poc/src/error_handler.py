"""Centralized error types and helpers for the MCP POC.

Provides:
- custom exception classes (ServiceError, NotFoundError, ValidationError)
- helper `format_error` to turn exceptions into serializable dicts
- `http_exception_handler` decorator for simple flask/fastapi/express-style handlers

Place this file at: `mcp-poc/src/error_handler.py` and import where needed.
"""
from __future__ import annotations

import logging, traceback
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class ServiceError(Exception):
    """Generic application-level error."""

    def __init__(self, message: str, code: Optional[str] = None, details: Optional[Any] = None, http_status: int = 500):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details
        self.http_status = http_status


class NotFoundError(ServiceError):
    def __init__(self, message: str = "not found", details: Optional[Any] = None):
        super().__init__(message, code="not_found", details=details, http_status=404)


class ValidationError(ServiceError):
    def __init__(self, message: str = "validation error", details: Optional[Any] = None):
        super().__init__(message, code="validation_error", details=details, http_status=400)


def format_error(exc: Exception, include_trace: bool = False) -> Dict[str, Any]:
    """Turn an exception into a serializable dict suitable for HTTP responses or logs."""
    if isinstance(exc, ServiceError):
        payload = {
            "error": {
                "message": exc.message,
                "code": exc.code,
            },
            "http_status": exc.http_status,
        }
        if exc.details is not None:
            payload["error"]["details"] = exc.details
        if include_trace:
            payload["error"]["trace"] = traceback.format_exc()
        return payload

    # Non-ServiceError exceptions
    logger.exception("Unexpected error: %s", exc)
    payload = {
        "error": {
            "message": str(exc),
            "code": "internal_error",
        },
        "http_status": 500,
    }
    if include_trace:
        payload["error"]["trace"] = traceback.format_exc()
    return payload


def http_exception_handler(fn):
    """Decorator for simple synchronous HTTP handlers.

    The decorated function may raise ServiceError or any other exception. The
    decorator catches and returns a tuple (body, status_code) which you can
    directly return from Flask/FastAPI view functions or adapt for other frameworks.

    Usage (Flask style):
        @app.route('/x')
        def x():
            body, status = handler()
            return jsonify(body), status
    """

    def wrapper(*args, **kwargs):
        try:
            result = fn(*args, **kwargs)
            return result, 200
        except ServiceError as se:
            body = format_error(se, include_trace=False)
            return body, se.http_status
        except Exception as e:
            body = format_error(e, include_trace=False)
            return body, 500

    return wrapper
