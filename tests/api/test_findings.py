"""Tests for finding API endpoints."""

from __future__ import annotations

import pytest
from verdis.db.repos.project_repo import ProjectRepository
from verdis.db.repos.session_repo import SessionRepository
from verdis.db.repos.sqlite_store import SQLiteFindingsStore


async def _seed_project_with_findings(session_factory, count=3):
    """Seed a project with test findings and return (project_id, session_id)."""
    project_repo = ProjectRepository(session_factory)
    session_repo = SessionRepository(session_factory)
    store = SQLiteFindingsStore(session_factory)

    project_id = await project_repo.save_project(
        name="test-project",
        path="/tmp/test",  # noqa: S108
        file_count=5,
    )
    run_id = await session_repo.create_session(project_id)

    findings = [
        {
            "file_path": f"/tmp/test/file{i}.py",  # noqa: S108
            "title": f"Test Finding {i}",
            "description": f"Description for finding {i}",
            "severity": ["CRITICAL", "HIGH", "MEDIUM"][i % 3],
            "confidence": "Likely",
            "rule_id": f"TST{i:03d}",
            "agent_name": "CTO Advisor",
            "line_start": i * 10 + 1,
            "line_end": i * 10 + 5,
            "fingerprint": f"fp{i:016d}",
        }
        for i in range(count)
    ]
    await store.save_findings(project_id, run_id, findings)
    return project_id, run_id


@pytest.mark.unit()
class TestFindingsEndpoints:
    async def test_list_findings_requires_project_id(self, client):
        resp = await client.get("/api/findings")
        assert resp.status_code == 422

    async def test_list_findings_empty(self, client, session_factory):
        repo = ProjectRepository(session_factory)
        pid = await repo.save_project(name="empty", path="/tmp/empty")  # noqa: S108
        resp = await client.get(f"/api/findings?project_id={pid}")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_findings_with_data(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory, count=3)
        resp = await client.get(f"/api/findings?project_id={pid}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3

    async def test_list_findings_filter_severity(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory, count=3)
        resp = await client.get(f"/api/findings?project_id={pid}&severity=CRITICAL")
        assert resp.status_code == 200
        data = resp.json()
        assert all(f["severity"] == "CRITICAL" for f in data)

    async def test_list_findings_invalid_severity(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory)
        resp = await client.get(f"/api/findings?project_id={pid}&severity=INVALID")
        assert resp.status_code == 400

    async def test_get_finding_detail(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory)
        # Get the first finding
        resp = await client.get(f"/api/findings?project_id={pid}")
        finding_id = resp.json()[0]["id"]

        resp = await client.get(f"/api/findings/{finding_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == finding_id
        assert "evidence_records" in data
        assert "state_transitions" in data

    async def test_get_finding_not_found(self, client):
        resp = await client.get("/api/findings/nonexistent-id")
        assert resp.status_code == 404

    async def test_get_finding_history(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory)
        resp = await client.get(f"/api/findings?project_id={pid}")
        finding_id = resp.json()[0]["id"]

        resp = await client.get(f"/api/findings/{finding_id}/history")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    async def test_triage_acknowledge(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory)
        resp = await client.get(f"/api/findings?project_id={pid}")
        finding_id = resp.json()[0]["id"]

        resp = await client.patch(
            f"/api/findings/{finding_id}/state",
            json={"state": "ACKNOWLEDGED", "reason": "reviewed"},
        )
        assert resp.status_code == 200
        assert resp.json()["new_state"] == "ACKNOWLEDGED"

    async def test_triage_dismiss(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory)
        resp = await client.get(f"/api/findings?project_id={pid}")
        finding_id = resp.json()[0]["id"]

        resp = await client.patch(
            f"/api/findings/{finding_id}/state",
            json={"state": "DISMISSED", "reason": "not relevant"},
        )
        assert resp.status_code == 200
        assert resp.json()["new_state"] == "DISMISSED"

    async def test_triage_reopen(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory)
        resp = await client.get(f"/api/findings?project_id={pid}")
        finding_id = resp.json()[0]["id"]

        # First dismiss, then reopen
        await client.patch(
            f"/api/findings/{finding_id}/state",
            json={"state": "DISMISSED"},
        )
        resp = await client.patch(
            f"/api/findings/{finding_id}/state",
            json={"state": "NEW"},
        )
        assert resp.status_code == 200
        assert resp.json()["new_state"] == "NEW"

    async def test_triage_invalid_transition(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory)
        resp = await client.get(f"/api/findings?project_id={pid}")
        finding_id = resp.json()[0]["id"]

        # Can't go from NEW directly to CLOSED
        resp = await client.patch(
            f"/api/findings/{finding_id}/state",
            json={"state": "CLOSED"},
        )
        assert resp.status_code == 400

    async def test_bulk_triage(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory, count=3)
        resp = await client.get(f"/api/findings?project_id={pid}")
        ids = [f["id"] for f in resp.json()]

        resp = await client.post(
            "/api/findings/bulk-triage",
            json={"finding_ids": ids, "state": "ACKNOWLEDGED"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["updated"] == 3
        assert data["errors"] == []

    async def test_findings_stats(self, client, session_factory):
        pid, _ = await _seed_project_with_findings(session_factory, count=3)
        resp = await client.get(f"/api/findings/stats/{pid}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_count"] == 3
        assert "by_severity" in data
