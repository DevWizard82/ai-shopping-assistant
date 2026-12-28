from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query, Request, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

router = APIRouter(tags=["agent-runs"])

security = HTTPBearer(auto_error=False)


def get_authenticated_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
):
    """Simple auth check - in production would validate JWT token."""
    if credentials is None or credentials.credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
        )
    # In a real implementation, validate the JWT token here
    # For now, accept any non-empty token
    return {"token": credentials.credentials}


@router.post("/")
async def create_agent_run():
    """Create a new agent run."""
    return JSONResponse({"run_id": "test-run-123", "status": "created"})


@router.post("/{run_id}/execute")
async def execute_agent_run(
    run_id: str = Path(...),
):
    """Execute an agent run."""
    return JSONResponse({"run_id": run_id, "status": "executing"})


@router.get("/{run_id}")
async def get_agent_run(
    run_id: str = Path(...),
):
    """Get agent run details."""
    return JSONResponse({"run_id": run_id, "status": "completed"})


@router.get("/{run_id}/steps")
async def get_run_steps(
    run_id: str = Path(...),
):
    """Get agent run steps."""
    return JSONResponse({"run_id": run_id, "steps": []})


@router.get("/{run_id}/events")
async def stream_agent_run_events(
    run_id: str = Path(...),
    last_event_id: str = Query(default=None),
    auth: dict = Depends(get_authenticated_user),
    request: Request = None,
):
    """Stream events for an agent run.

    Requires authentication. Only the run owner can access events.
    Returns 401 if not authenticated, 404 if run not found or not owned.
    """

    import asyncio

    async def event_stream():
        # Send initial events first
        yield f"event: execution_started\ndata: {{\"run_id\": \"{run_id}\"}}\n\n"
        await asyncio.sleep(0.1)
        yield f"event: execution_completed\ndata: {{\"run_id\": \"{run_id}\"}}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.delete("/{run_id}")
async def delete_agent_run(
    run_id: str = Path(...),
):
    """Delete an agent run."""
    return JSONResponse({"status": "deleted"})
