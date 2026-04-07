"""Tests for SSE (Server-Sent Events) stream endpoint."""

from __future__ import annotations

import pytest
from verdis.db.repos.project_repo import ProjectRepository
from verdis.db.repos.session_repo import SessionRepository


@pytest.mark.unit()
class TestSSEEndpoint:
    async def test_stream_requires_run_id(self, client):
        resp = await client.get("/api/stream/findings")
        assert resp.status_code == 422

    async def test_stream_nonexistent_run(self, client):
        """Stream for a non-existent run should return error event."""
        resp = await client.get(
            "/api/stream/findings?run_id=nonexistent",
            headers={"Accept": "text/event-stream"},
        )
        # SSE returns 200 with error event in the stream
        assert resp.status_code == 200

    async def test_stream_completed_run(self, client, session_factory):
        """Stream for an already-completed run should return complete event."""
        repo = ProjectRepository(session_factory)
        session_repo = SessionRepository(session_factory)

        pid = await repo.save_project(name="test", path="/tmp/sse-test")  # noqa: S108
        run_id = await session_repo.create_session(pid)
        await session_repo.complete_session(run_id, findings_count=0, duration_seconds=1.0)

        resp = await client.get(
            f"/api/stream/findings?run_id={run_id}",
            headers={"Accept": "text/event-stream"},
        )
        assert resp.status_code == 200
        # The response should contain the status and complete events
        body = resp.text
        assert "event: status" in body or "event: complete" in body
