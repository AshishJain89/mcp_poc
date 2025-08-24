"""Agentic orchestrator: coordinates Rundeck jobs and ServiceNow incidents.

Features:
- Async-friendly orchestrator with background polling of executions
- Submits jobs via provided RundeckClient and persists state via WorkflowStateInterface
- Creates ServiceNow incidents on failures (configurable)

Design notes:
- The Rundeck and ServiceNow clients are synchronous (requests-based) so the
  orchestrator runs those calls inside ``asyncio.to_thread`` to avoid blocking
  the event loop.
- The orchestrator is intentionally small and testable. It stores only
  references (workflow_id, execution_id) and delegates persistence to the
  provided state backend.

Example usage:
    orchestrator = AgenticOrchestrator()
    await orchestrator.start()
    wid = await orchestrator.submit_job('deploy', job_id='1234-uuid', options={'env':'prod'})
    # later
    await orchestrator.stop()
"""
from __future__ import annotations

import asyncio, logging
from typing import Any, Dict, Optional

from src.clients.rundeck_client import RundeckClient
from src.clients.servicenow_client import ServiceNowClient
from src.config import settings
from src.workflow_state import InMemoryWorkflowState, WorkflowStateInterface

logger = logging.getLogger(__name__)


class AgenticOrchestrator:
    def __init__(
        self,
        rundeck_client: Optional[RundeckClient] = None,
        servicenow_client: Optional[ServiceNowClient] = None,
        state: Optional[WorkflowStateInterface] = None,
        poll_interval: int = 5,
    ) -> None:
        self.rundeck = rundeck_client or RundeckClient()
        self.servicenow = servicenow_client
        self.state = state or InMemoryWorkflowState()
        self.poll_interval = poll_interval

        self._runner_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        """Start background tasks (polling loop)."""
        logger.info("Starting orchestrator")
        if self._runner_task and not self._runner_task.done():
            logger.debug("Orchestrator already running")
            return
        self._stop_event.clear()
        self._runner_task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        """Stop background tasks and wait for graceful shutdown."""
        logger.info("Stopping orchestrator")
        self._stop_event.set()
        if self._runner_task:
            await self._runner_task

    async def submit_job(
        self,
        workflow_name: str,
        job_id: str,
        options: Optional[Dict[str, Any]] = None,
        create_incident_on_fail: bool = False,
    ) -> str:
        """Submit a job to Rundeck and create a workflow record.

        Returns workflow_id (internal id) so callers can query status.
        """
        # create workflow record
        workflow_id = await self.state.create_workflow(name=workflow_name, metadata={"job_id": job_id})
        await self.state.update_workflow(workflow_id, status="queued")

        # perform blocking run_job in thread
        logger.info("Submitting Rundeck job %s for workflow %s", job_id, workflow_id)
        try:
            result = await asyncio.to_thread(self.rundeck.run_job, job_id, options or {})
        except Exception as e:
            logger.exception("Failed to submit job %s: %s", job_id, e)
            # mark as failed
            await self.state.update_workflow(workflow_id, status="failed")
            if create_incident_on_fail and self.servicenow:
                await asyncio.to_thread(self._create_failure_incident, workflow_id, job_id, str(e))
            raise

        # attempt to extract execution id
        exec_id = self._extract_execution_id(result)
        await self.state.update_workflow(workflow_id, status="running", execution_id=exec_id, metadata={**(await self.state.get_workflow(workflow_id)).metadata, "rundeck_result": result})
        logger.info("Workflow %s started execution %s", workflow_id, exec_id)
        return workflow_id

    def _extract_execution_id(self, rundeck_response: Any) -> Optional[str]:
        """Robust extraction of an execution id from common Rundeck responses."""
        try:
            if not rundeck_response:
                return None
            if isinstance(rundeck_response, dict):
                # common patterns
                for candidate in ("id", "execution", "result", "executionId", "jobExecutionId"):
                    if candidate in rundeck_response and isinstance(rundeck_response[candidate], (str, int)):
                        return str(rundeck_response[candidate])
                # nested: execution: { id: '...' }
                if "execution" in rundeck_response and isinstance(rundeck_response["execution"], dict):
                    if "id" in rundeck_response["execution"]:
                        return str(rundeck_response["execution"]["id"])
                # sometimes result object contains execution
                if "result" in rundeck_response and isinstance(rundeck_response["result"], dict):
                    if "id" in rundeck_response["result"]:
                        return str(rundeck_response["result"]["id"])
            # fallback: nothing found
            return None
        except Exception:
            logger.exception("Error extracting execution id from Rundeck response")
            return None

    async def _run_loop(self) -> None:
        """Background loop that polls running executions and updates workflow state."""
        logger.info("Orchestrator loop started (poll_interval=%s)", self.poll_interval)
        while not self._stop_event.is_set():
            try:
                await self._poll_running_workflows()
            except Exception:
                logger.exception("Error in orchestrator poll loop")
            await asyncio.sleep(self.poll_interval)
        logger.info("Orchestrator loop stopped")

    async def _poll_running_workflows(self) -> None:
        # Fetch workflows with status 'running'
        running = await self.state.list_workflows(status="running")
        for wf in running:
            exec_id = wf.execution_id
            if not exec_id:
                logger.debug("Workflow %s has no execution id yet", wf.id)
                continue
            # call blocking get_execution in thread
            try:
                result = await asyncio.to_thread(self.rundeck.get_execution, exec_id)
            except Exception as e:
                logger.exception("Failed to fetch execution %s for workflow %s: %s", exec_id, wf.id, e)
                continue

            # inspect result and update status
            new_status = self._interpret_execution_state(result)
            await self.state.update_workflow(wf.id, status=new_status, metadata={**wf.metadata, "last_rundeck": result})
            # if terminal and failed -> optionally create incident
            if new_status in ("failed", "error"):
                logger.warning("Workflow %s execution %s ended with status %s", wf.id, exec_id, new_status)
                if self.servicenow:
                    await asyncio.to_thread(self._create_failure_incident, wf.id, wf.metadata.get("job_id"), str(result))

    def _interpret_execution_state(self, execution_response: Any) -> str:
        """Map Rundeck execution response to a small set of internal statuses.

        This is conservative: treat unknown as 'running' unless we can detect a final state.
        """
        try:
            # Many Rundeck responses include an 'execution' object with 'status' or 'state'
            data = execution_response if isinstance(execution_response, dict) else {}
            # common fields to check
            for field in ("status", "state", "result", "completed", "failed", "executionState"):
                if field in data:
                    val = data[field]
                    if isinstance(val, str):
                        lv = val.lower()
                        if "suc" in lv or "succe" in lv or lv in ("successful", "succeeded", "success"):
                            return "succeeded"
                        if "fail" in lv or lv in ("failed", "error", "aborted"):
                            return "failed"
                        if lv in ("running", "running"):
                            return "running"
                    if isinstance(val, bool):
                        return "succeeded" if not val else "failed"
            # fallback: inspect nested execution
            if "execution" in data and isinstance(data["execution"], dict):
                return self._interpret_execution_state(data["execution"])
            # unknown -> keep running
            return "running"
        except Exception:
            logger.exception("Error interpreting execution state")
            return "running"

    def _create_failure_incident(self, workflow_id: str, job_id: Optional[str], details: str) -> None:
        """Synchronous helper that creates a ServiceNow incident (called via executor).

        This runs in a thread to avoid blocking the event loop.
        """
        if not self.servicenow:
            logger.debug("ServiceNow client not configured; skipping incident creation")
            return
        title = f"Orchestrator failure: workflow {workflow_id}"
        body = {
            "short_description": title,
            "description": f"Workflow {workflow_id} for job {job_id} failed. Details: {details}",
            "u_orchestrator_workflow_id": workflow_id,
        }
        try:
            logger.info("Creating ServiceNow incident for workflow %s", workflow_id)
            self.servicenow.create_incident(body)
        except Exception:
            logger.exception("Failed to create ServiceNow incident for workflow %s", workflow_id)

    async def get_workflow_status(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        wf = await self.state.get_workflow(workflow_id)
        return wf.dict() if wf else None


__all__ = ["AgenticOrchestrator"]
