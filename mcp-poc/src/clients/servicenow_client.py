"""
ServiceNow Table API client (incident focus).
Implements basic helpers over the Table API for the `incident` table:
    - create_incident
    - get_incident
    - query_incidents
    - update_incident
    - resolve_incident
Reads credentials from `src.config.settings` by default but accepts overrides.
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional
from requests import Session
from src.config import settings
from src.utils.http import get_retry_session, request_with_timeout

import logging

logger = logging.getLogger(__name__)

class ServiceNowClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        session: Optional[Session] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        self.base_url = (base_url or str(settings.servicenow_url)).rstrip("/")
        self.user = user or settings.servicenow_user
        self.password = password or (settings.servicenow_password.get_secret_value() if settings.servicenow_password else None)
        self.timeout = timeout or settings.request_timeout_seconds
        self.session = session or get_retry_session(retries=(max_retries or settings.max_retries))

        if not self.base_url or not self.user or not self.password:
            raise ValueError("ServiceNow base_url, user and password must be provided")
        
        # configure auth on session
        self.session.auth = (self.user, self.password)
        self.session.headers.update({"Accept": "application/json", "Content-Type": "application/json",})
    
    def _url(self, path: str) -> str:
        return f"{self.base_url.rstrip('/')}/api/now/{path.lstrip('/') }"


    def create_incident(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create an incident record in ServiceNow.
        payload: dict of fields accepted by the incident table (short_description, description etc.)
        returns parsed JSON (data.result)
        """
        url = self._url("table/incident")
        data = request_with_timeout(self.session, "POST", url, json=payload, timeout=self.timeout)
        return data


    def get_incident(self, sys_id: str, fields: Optional[List[str]] = None, display_value: bool = False) -> Dict[str, Any]:
        params = {}
        if fields:
            params["sysparm_fields"] = ",".join(fields)
        if display_value:
            params["sysparm_display_value"] = "true"
        url = self._url(f"table/incident/{sys_id}")
        return request_with_timeout(self.session, "GET", url, params=params, timeout=self.timeout)
    
    def query_incidents(
        self,
        query: str = "",
        limit: int = 50,
        offset: int = 0,
        fields: Optional[List[str]] = None,
        display_value: bool = False,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {"sysparm_query": query or ""}
        params.update({"sysparm_limit": str(limit), "sysparm_offset": str(offset)})
        if fields:
            params["sysparm_fields"] = ",".join(fields)
        if display_value:
            params["sysparm_display_value"] = "true"
        url = self._url("table/incident")
        return request_with_timeout(self.session, "GET", url, params=params, timeout=self.timeout)

    def update_incident(self, sys_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = self._url(f"table/incident/{sys_id}")
        return request_with_timeout(self.session, "PATCH", url, json=payload, timeout=self.timeout)

    def resolve_incident(self, sys_id: str, close_code: str = "Closed/Resolved by Caller", close_notes: str = "Resolved via API") -> Dict[str, Any]:
        payload = {"state": "6", "close_code": close_code, "close_notes": close_notes}
        return self.update_incident(sys_id, payload)