"""Tests for the health endpoint."""

from __future__ import annotations

import pytest


@pytest.mark.unit()
class TestHealthEndpoint:
    async def test_health_returns_ok(self, client):
        resp = await client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data

    async def test_health_no_auth_required(self, unauthenticated_client):
        """Health endpoint should work without session token."""
        resp = await unauthenticated_client.get("/api/health")
        assert resp.status_code == 200
