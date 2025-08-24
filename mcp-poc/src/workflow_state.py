"""In-memory workflow state store.

Provides a simple, thread-safe, async-friendly in-memory implementation that
can be used during development and tests. The interface is intentionally small
and pluggable so you can later swap in Redis/DB-backed implementations.

Primary classes:
- WorkflowRecord: pydantic model describing a workflow/execution entry
- WorkflowStateInterface: small interface describing required operations
- InMemoryWorkflowState: production-ready in-memory implementation

Usage:
    from src.workflow_state import InMemoryWorkflowState
    state = InMemoryWorkflowState()
    wid = state.create_workflow(name="deploy", metadata={"user":"ashish"})
    state.update_workflow(wid, status="running")

This file is intentionally dependency-light (pydantic only) and safe to import
in tests.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class WorkflowRecord(BaseModel):
    id: str
    name: str
    status: str
    created_at: datetime
    updated_at: datetime
    execution_id: Optional[str] = None
    steps: List[Dict[str, Any]] = []
    metadata: Dict[str, Any] = {}
    events: List[Dict[str, Any]] = []


class WorkflowStateInterface:
    """Interface / abstract expected methods for a workflow state backend."""

    async def create_workflow(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        raise NotImplementedError

    async def update_workflow(self, workflow_id: str, **fields: Any) -> WorkflowRecord:
        raise NotImplementedError

    async def get_workflow(self, workflow_id: str) -> Optional[WorkflowRecord]:
        raise NotImplementedError

    async def list_workflows(self, status: Optional[str] = None) -> List[WorkflowRecord]:
        raise NotImplementedError

    async def delete_workflow(self, workflow_id: str) -> None:
        raise NotImplementedError

    async def append_event(self, workflow_id: str, event: Dict[str, Any]) -> WorkflowRecord:
        raise NotImplementedError


class InMemoryWorkflowState(WorkflowStateInterface):
    """Simple in-memory state store. Uses an asyncio.Lock for concurrency safety.

    This is suitable for local development and tests. Data is not persisted.
    """

    def __init__(self) -> None:
        self._store: Dict[str, WorkflowRecord] = {}
        self._lock = asyncio.Lock()

    async def create_workflow(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        metadata = metadata or {}
        wid = str(uuid.uuid4())
        now = datetime.utcnow()
        rec = WorkflowRecord(
            id=wid,
            name=name,
            status="created",
            created_at=now,
            updated_at=now,
            execution_id=None,
            steps=[],
            metadata=metadata,
            events=[],
        )
        async with self._lock:
            self._store[wid] = rec
        logger.debug("Created workflow %s (%s)", wid, name)
        return wid

    async def update_workflow(self, workflow_id: str, **fields: Any) -> WorkflowRecord:
        async with self._lock:
            rec = self._store.get(workflow_id)
            if not rec:
                raise KeyError(f"workflow {workflow_id} not found")

            # Use pydantic .copy(update=...) to validate fields
            updated = rec.copy(update={**fields, "updated_at": datetime.utcnow()})
            self._store[workflow_id] = updated
            logger.debug("Updated workflow %s: %s", workflow_id, fields)
            return updated

    async def get_workflow(self, workflow_id: str) -> Optional[WorkflowRecord]:
        async with self._lock:
            rec = self._store.get(workflow_id)
            return rec

    async def list_workflows(self, status: Optional[str] = None) -> List[WorkflowRecord]:
        async with self._lock:
            items = list(self._store.values())
        if status:
            items = [r for r in items if r.status == status]
        return items

    async def delete_workflow(self, workflow_id: str) -> None:
        async with self._lock:
            if workflow_id in self._store:
                del self._store[workflow_id]
                logger.debug("Deleted workflow %s", workflow_id)

    async def append_event(self, workflow_id: str, event: Dict[str, Any]) -> WorkflowRecord:
        async with self._lock:
            rec = self._store.get(workflow_id)
            if not rec:
                raise KeyError(f"workflow {workflow_id} not found")
            events = list(rec.events) + [event]
            updated = rec.copy(update={"events": events, "updated_at": datetime.utcnow()})
            self._store[workflow_id] = updated
            logger.debug("Appended event to %s: %s", workflow_id, event)
            return updated


# Convenience synchronous wrappers for code that prefers sync calls (tests/helpers)
class SyncInMemoryWorkflowState(InMemoryWorkflowState):
    """Provide sync wrappers for the async methods using asyncio.get_event_loop().run_until_complete.

    Use sparingly (mainly for quick scripts/tests)."""

    def _sync(self, coro):
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Running under an event loop; fallback to creating a new loop (rare in tests)
            new_loop = asyncio.new_event_loop()
            try:
                return new_loop.run_until_complete(coro)
            finally:
                new_loop.close()
        return loop.run_until_complete(coro)

    def create_workflow_sync(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        return self._sync(self.create_workflow(name, metadata))

    def update_workflow_sync(self, workflow_id: str, **fields: Any) -> WorkflowRecord:
        return self._sync(self.update_workflow(workflow_id, **fields))

    def get_workflow_sync(self, workflow_id: str) -> Optional[WorkflowRecord]:
        return self._sync(self.get_workflow(workflow_id))

    def list_workflows_sync(self, status: Optional[str] = None) -> List[WorkflowRecord]:
        return self._sync(self.list_workflows(status))


__all__ = ["WorkflowRecord", "WorkflowStateInterface", "InMemoryWorkflowState", "SyncInMemoryWorkflowState"]
