"""Tests for project API endpoints."""

from __future__ import annotations

import pytest
from verdis.db.repos.project_repo import ProjectRepository


@pytest.mark.unit()
class TestProjectsEndpoint:
    async def test_list_projects_empty(self, client):
        resp = await client.get("/api/projects")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_projects_with_data(self, client, session_factory):
        repo = ProjectRepository(session_factory)
        await repo.save_project(
            name="test-project",
            path="/tmp/test-project",  # noqa: S108
            file_count=10,
        )

        resp = await client.get("/api/projects")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "test-project"
        assert data[0]["findings_count"] == 0
