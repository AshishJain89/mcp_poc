"""FastAPI HTTP server for the MCP Orchestrator.

Exposes endpoints for:
- health check
- workflow submission
- workflow status lookup

Location: mcp-poc/src/services/http_server.py
"""

from __future__ import annotations

import asyncio, logging
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from src.agentic_orchestrator import AgenticOrchestrator
from src.clients.rundeck_client import RundeckClient
from src.clients.servicenow_client import ServiceNowClient
from src.config import settings
from src.error_handler import ServiceError, format_error
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
setup_logging()


app = FastAPI(title="MCP Orchestrator API", version="0.1.0")

from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request

# Enable CORS for later frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info("Request: %s %s", request.method, request.url.path)
    response = await call_next(request)
    logger.info("Response status: %s", response.status_code)
    return response


# Initialize orchestrator with clients
rundeck_client = RundeckClient()
servicenow_client = (
    ServiceNowClient()
    if (settings.SERVICENOW_URL and \
        settings.SERVICENOW_USER and \
        settings.SERVICENOW_PASSWORD)
    else None
)
orchestrator = AgenticOrchestrator(rundeck_client, servicenow_client)


class WorkflowRequest(BaseModel):
    workflow_name: str
    job_id: str
    options: Optional[Dict[str, Any]] = None
    create_incident_on_fail: bool = False


@app.on_event("startup")
async def on_startup():
    await orchestrator.start()
    logger.info("HTTP server started; orchestrator running")


@app.on_event("shutdown")
async def on_shutdown():
    await orchestrator.stop()
    logger.info("HTTP server stopped; orchestrator stopped")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/workflows")
async def submit_workflow(req: WorkflowRequest):
    try:
        workflow_id = await orchestrator.submit_job(
            workflow_name=req.workflow_name,
            job_id=req.job_id,
            options=req.options,
            create_incident_on_fail=req.create_incident_on_fail,
        )
        wf_status = await orchestrator.get_workflow_status(workflow_id)
        return {"workflow_id": workflow_id, "status": wf_status.get("status")}
    except ServiceError as e:
        body = format_error(e)
        raise HTTPException(status_code=e.http_status, detail=body["error"])
    except Exception as e:
        logger.exception("Error submitting workflow")
        body = format_error(e)
        raise HTTPException(status_code=500, detail=body["error"])


@app.get("/workflows/{workflow_id}")
async def get_workflow_status(workflow_id: str):
    try:
        wf = await orchestrator.get_workflow_status(workflow_id)
        if not wf:
            raise HTTPException(status_code=404, detail={"message": "workflow not found"})
        return wf
    except ServiceError as e:
        body = format_error(e)
        raise HTTPException(status_code=e.http_status, detail=body["error"])
    except Exception as e:
        logger.exception("Error getting workflow status")
        body = format_error(e)
        raise HTTPException(status_code=500, detail=body["error"])


# Entrypoint for running directly (useful outside Docker)
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
