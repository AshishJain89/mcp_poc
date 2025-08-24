"""HTTP helpers: session with retries and small request wrapper.


Provides:
    - get_retry_session: returns a requests.Session with a mounted HTTPAdapter configured
    for retries/backoff using urllib3.util.retry.Retry.
    - request_with_timeout: thin wrapper that calls session.request and raises requests.HTTPError
    on bad status codes, returning response.json() when possible.


Usage:
    from src.utils.http import get_retry_session, request_with_timeout
    session = get_retry_session(retries=3, backoff_factor=0.5)
    data = request_with_timeout(session, 'GET', url, timeout=10)
"""

from __future__ import annotations

import logging, requests
from typing import Any, Dict, Optional
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


def get_retry_session(
    retries: int = 3,
    backoff_factor: float = 0.5,
    status_forcelist: Optional[list] = None,
    allowed_methods: Optional[frozenset] = None,
) -> requests.Session:
    """
    Return a requests.Session configured with retry/backoff.
    Defaults are sensible for typical APIs: retry on 429/5xx, exponential backoff.
    """
    status_forcelist = status_forcelist or [429, 502, 503, 504]
    allowed_methods = allowed_methods or frozenset(["HEAD", "GET", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"]) # allow retry for all
    session = requests.Session()
    retry = Retry(
        total=retries,
        read=retries,
        connect=retries,
        backoff_factor=backoff_factor,
        status_forcelist=status_forcelist,
        allowed_methods=allowed_methods,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session




def request_with_timeout(
    session: requests.Session,
    method: str,
    url: str,
    timeout: Optional[float] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    """
    Perform a request using provided session, raise on HTTP errors.
    Returns parsed JSON when possible; otherwise raises requests.HTTPError.
    """
    timeout = timeout or 30
    logger.debug("HTTP %s %s timeout=%s kwargs=%s", method, url, timeout, {k: "<redacted>" if k.lower().find("auth") >= 0 or k.lower().find("token") >= 0 else v for k, v in kwargs.items()})
    resp = session.request(method=method, url=url, timeout=timeout, **kwargs)
    # Raise a requests.HTTPError with response attached for caller to inspect
    try:
        resp.raise_for_status()
    except requests.HTTPError as exc:
        # Attach response body in the exception for easier debugging
        logger.error("HTTP error for %s %s: status=%s body=%s", method, url, resp.status_code, resp.text)
        raise


    # Try to return JSON, else return a dict with raw text
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type:
        return resp.json()
    return {"text": resp.text}