"""Tests for security middleware — host validation, session token auth, CORS."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from tests.api.conftest import TEST_PORT, TEST_TOKEN


@pytest.mark.unit()
class TestHostValidation:
    async def test_valid_localhost_host(self, client):
        resp = await client.get("/api/health")
        assert resp.status_code == 200

    async def test_valid_127_host(self, app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:7680",
            headers={"Host": "127.0.0.1:7680"},
        ) as c:
            resp = await c.get("/api/health")
            assert resp.status_code == 200

    async def test_invalid_host_blocked(self, app):
        """DNS rebinding attack: external Host header should be rejected."""
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:7680",
            headers={
                "Host": "evil.attacker.com",
                "X-Session-Token": TEST_TOKEN,
            },
        ) as c:
            resp = await c.get("/api/projects")
            assert resp.status_code == 403
            assert "Invalid host" in resp.json()["detail"]


@pytest.mark.unit()
class TestSessionTokenAuth:
    async def test_missing_token_rejected(self, unauthenticated_client):
        resp = await unauthenticated_client.get("/api/projects")
        assert resp.status_code == 401

    async def test_wrong_token_rejected(self, app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:7680",
            headers={
                "Host": "127.0.0.1:7680",
                "X-Session-Token": "wrong-token",
            },
        ) as c:
            resp = await c.get("/api/projects")
            assert resp.status_code == 401

    async def test_valid_token_accepted(self, client):
        resp = await client.get("/api/projects")
        assert resp.status_code == 200

    async def test_health_skips_auth(self, unauthenticated_client):
        resp = await unauthenticated_client.get("/api/health")
        assert resp.status_code == 200


@pytest.mark.unit()
class TestCORS:
    async def test_cors_allows_localhost_origin(self, app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:7680",
            headers={
                "Host": "127.0.0.1:7680",
                "Origin": f"http://127.0.0.1:{TEST_PORT}",
            },
        ) as c:
            resp = await c.options(
                "/api/projects",
                headers={
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "X-Session-Token",
                },
            )
            assert resp.status_code == 200
            assert "access-control-allow-origin" in resp.headers

    async def test_cors_blocks_external_origin(self, app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:7680",
            headers={
                "Host": "127.0.0.1:7680",
                "Origin": "http://evil.com",
            },
        ) as c:
            resp = await c.options(
                "/api/projects",
                headers={
                    "Access-Control-Request-Method": "GET",
                },
            )
            # CORS middleware should not include the origin in the response
            allow_origin = resp.headers.get("access-control-allow-origin", "")
            assert "evil.com" not in allow_origin
