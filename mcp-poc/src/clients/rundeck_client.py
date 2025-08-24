"""Rundeck API client wrapper using requests + retry session.

Simple, focused methods implemented:
    - run_job(job_id, options)
    - get_execution(exec_id)
    - get_job(job_id)

Drop this file under `src/clients/` and import as:
    from src.clients.rundeck_client import RundeckClient

The client reads default config from `src.config.settings` but also accepts overrides.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from requests import Session

from src.config import settings
from src.utils.http import get_retry_session, request_with_timeout

logger = logging.getLogger(__name__)


class RundeckClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        token: Optional[str] = None,
        session: Optional[Session] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        self.base_url = (base_url or settings.rundeck_url).rstrip("/")
        self.token = token or (settings.rundeck_token.get_secret_value() if settings.rundeck_token else None)
        self.timeout = timeout or settings.request_timeout_seconds
        self.session = session or get_retry_session(retries=(max_retries or settings.max_retries))

        if not self.base_url or not self.token:
            raise ValueError("Rundeck URL and token must be provided either via Settings or constructor")
        
        # Pre-set headers on the session for convenience
        self.session.headers.update({
            "X-Rundeck-Auth-Token": self.token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    def _url(self, path: str) -> str:
        return f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"

    def run_job(self, job_id: str, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
            Trigger a Rundeck job by jobId (UUID or path id). Returns parsed JSON response.
            Example: POST /api/41/job/{jobId}/run with body { options: { ... } }
        """
        path = f"api/41/job/{job_id}/run"
        url = self._url(path)
        payload = {"options": options or {}}

        logger.info("Triggering Rundeck job %s", job_id)
        return request_with_timeout(self.session, "POST", url, json=payload, timeout=self.timeout)

    def get_execution(self, exec_id: str) -> Dict[str, Any]:
        """
            Get execution details for an execution id.
            GET /api/41/execution/{execId}
        """
        url = self._url(f"api/41/execution/{exec_id}")
        return request_with_timeout(self.session, "GET", url, timeout=self.timeout)


    def get_job(self, job_id: str) -> Dict[str, Any]:
        """Get job metadata. Uses /api/41/job/{jobId}"""
        url = self._url(f"api/41/job/{job_id}")
        return request_with_timeout(self.session, "GET", url, timeout=self.timeout)