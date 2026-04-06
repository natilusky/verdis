"""Shared fixtures for API tests."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine
from verdis.api.server import create_app
from verdis.db.engine import get_session_factory
from verdis.db.models import Base

TEST_TOKEN = "test-session-token-for-testing"  # noqa: S105
TEST_PORT = 7680


@pytest.fixture()
async def engine():
    """Create an in-memory SQLite engine for testing."""
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest.fixture()
async def session_factory(engine):
    """Create a session factory from the test engine."""
    return get_session_factory(engine)


@pytest.fixture()
async def app(session_factory):
    """Create a FastAPI test app."""
    return create_app(
        session_token=TEST_TOKEN,
        port=TEST_PORT,
        session_factory=session_factory,
    )


@pytest.fixture()
async def client(app):
    """Create an authenticated httpx AsyncClient."""
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url=f"http://127.0.0.1:{TEST_PORT}",
        headers={
            "X-Session-Token": TEST_TOKEN,
            "Host": f"127.0.0.1:{TEST_PORT}",
        },
    ) as client:
        yield client


@pytest.fixture()
async def unauthenticated_client(app):
    """Create an httpx AsyncClient without session token."""
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url=f"http://127.0.0.1:{TEST_PORT}",
        headers={"Host": f"127.0.0.1:{TEST_PORT}"},
    ) as client:
        yield client
