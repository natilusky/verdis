# pyright: reportUnknownParameterType=false, reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false, reportMissingTypeArgument=false, reportUnknownArgumentType=false
"""SSE (Server-Sent Events) endpoint for live finding streams.

Uses sse-starlette EventSourceResponse with:
- request.is_disconnected() checks to prevent task leaks
- 15s keep-alive pings during long LLM generations
- Graceful cleanup on client disconnect
"""

from __future__ import annotations

import asyncio
import json

import structlog
from fastapi import APIRouter, Depends, Query
from sse_starlette import EventSourceResponse
from starlette.requests import Request  # noqa: TCH002

from verdis.api.deps import get_findings_store, get_session_repo
from verdis.db.repos.session_repo import SessionRepository  # noqa: TCH001
from verdis.db.repos.sqlite_store import SQLiteFindingsStore  # noqa: TCH001

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api", tags=["stream"])

# Shared event bus for broadcasting new findings from analysis runs.
# Maps run_id → list of asyncio.Queue consumers.
_subscribers: dict[str, list[asyncio.Queue[dict | None]]] = {}


def publish_finding(run_id: str, finding: dict) -> None:
    """Publish a finding event to all subscribers of a run."""
    for queue in _subscribers.get(run_id, []):
        queue.put_nowait(finding)


def publish_run_complete(run_id: str) -> None:
    """Signal that a run has completed — sends None sentinel to all subscribers."""
    for queue in _subscribers.get(run_id, []):
        queue.put_nowait(None)
    _subscribers.pop(run_id, None)


@router.get("/stream/findings")
async def stream_findings(
    request: Request,
    run_id: str = Query(..., description="Analysis run ID to stream findings for"),
    session_repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
    store: SQLiteFindingsStore = Depends(get_findings_store),  # noqa: B008
) -> EventSourceResponse:
    """Stream findings as they are discovered during an analysis run.

    Sends SSE events:
    - event: finding — a new finding was discovered
    - event: status — run status update (IN_PROGRESS, COMPLETED, FAILED)
    - event: complete — analysis finished, stream closes
    """

    async def event_generator():
        # Register as subscriber
        queue: asyncio.Queue[dict | None] = asyncio.Queue()
        _subscribers.setdefault(run_id, []).append(queue)

        try:
            # Send initial status
            run_info = await session_repo.get_session(run_id)
            if run_info is None:
                yield {
                    "event": "error",
                    "data": json.dumps({"detail": "Run not found"}),
                }
                return

            yield {
                "event": "status",
                "data": json.dumps(run_info),
                "id": "status-0",
            }

            # If already completed, send existing findings and close
            if run_info["status"] in ("COMPLETED", "FAILED"):
                yield {
                    "event": "complete",
                    "data": json.dumps({"status": run_info["status"]}),
                }
                return

            event_id = 0
            while True:
                if await request.is_disconnected():
                    logger.info("sse_client_disconnected", run_id=run_id)
                    break

                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    # No new findings — check if run finished.
                    # Keep-alive pings are handled by EventSourceResponse(ping=15).
                    run_info = await session_repo.get_session(run_id)
                    if run_info and run_info["status"] in ("COMPLETED", "FAILED"):
                        yield {
                            "event": "complete",
                            "data": json.dumps({"status": run_info["status"]}),
                        }
                        break
                    continue

                if item is None:
                    # Sentinel: run complete
                    yield {
                        "event": "complete",
                        "data": json.dumps({"status": "COMPLETED"}),
                    }
                    break

                event_id += 1
                yield {
                    "event": "finding",
                    "data": json.dumps(item),
                    "id": str(event_id),
                }

        except asyncio.CancelledError:
            logger.info("sse_stream_cancelled", run_id=run_id)
            raise
        finally:
            # Cleanup: remove subscriber
            subs = _subscribers.get(run_id, [])
            if queue in subs:
                subs.remove(queue)
            if not subs:
                _subscribers.pop(run_id, None)

    return EventSourceResponse(
        event_generator(),
        ping=15,
        send_timeout=30,
    )
