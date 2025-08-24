"""Unit tests for AgenticOrchestrator.

Run with:
    pytest -s -v tests/test_orchestrator.py
"""

import pytest

from src.agentic_orchestrator import AgenticOrchestrator
from src.workflow_state import WorkflowState


class DummyRundeck:
    def __init__(self):
        self.jobs_run = []

    async def run_job(self, job_id, options=None):
        self.jobs_run.append((job_id, options))
        return {"id": "exec-123"}

    async def get_execution_status(self, exec_id):
        return {"status": "failed" if "fail" in exec_id else "succeeded"}


class DummyServiceNow:
    def __init__(self):
        self.incidents = []

    async def create_incident(self, short_description, description):
        inc = {"number": "INC001", "short_description": short_description}
        self.incidents.append(inc)
        return inc


@pytest.mark.asyncio
async def test_submit_and_get_status_success():
    rundeck = DummyRundeck()
    snow = DummyServiceNow()
    orch = AgenticOrchestrator(rundeck, snow)

    await orch.start()
    wf_id = await orch.submit_job("testwf", "job-1")
    status = await orch.get_workflow_status(wf_id)

    assert status["status"] == "succeeded"
    await orch.stop()


@pytest.mark.asyncio
async def test_submit_and_incident_on_failure():
    rundeck = DummyRundeck()
    snow = DummyServiceNow()
    orch = AgenticOrchestrator(rundeck, snow)

    await orch.start()
    wf_id = await orch.submit_job(
        "failing-wf", "job-fail", create_incident_on_fail=True
    )
    status = await orch.get_workflow_status(wf_id)

    assert status["status"] == "failed"
    assert snow.incidents  # incident created
    await orch.stop()
