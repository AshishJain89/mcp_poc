"""Unit tests for RundeckClient and ServiceNowClient.

Run with:
    pytest -s -v tests/test_clients.py
"""

import pytest, respx
from httpx import Response

from src.clients.rundeck_client import RundeckClient
from src.clients.servicenow_client import ServiceNowClient


@pytest.mark.asyncio
@respx.mock
async def test_rundeck_run_job_success():
    client = RundeckClient()

    mock_route = respx.post(f"{client.base_url}/api/36/job/123/run").mock(
        return_value=Response(200, json={"id": "exec-1"})
    )

    result = await client.run_job("123", options={"foo": "bar"})

    assert result["id"] == "exec-1"
    assert mock_route.called


@pytest.mark.asyncio
@respx.mock
async def test_rundeck_get_execution_status():
    client = RundeckClient()

    mock_route = respx.get(f"{client.base_url}/api/36/execution/exec-1").mock(
        return_value=Response(200, json={"status": "succeeded"})
    )

    result = await client.get_execution_status("exec-1")
    assert result["status"] == "succeeded"
    assert mock_route.called


@pytest.mark.asyncio
@respx.mock
async def test_servicenow_create_incident():
    client = ServiceNowClient()

    mock_route = respx.post(f"{client.base_url}/api/now/table/incident").mock(
        return_value=Response(201, json={"result": {"number": "INC001"}})
    )

    incident = await client.create_incident(
        short_description="Job failed",
        description="The job exec-1 failed",
    )

    assert incident["number"] == "INC001"
    assert mock_route.called
