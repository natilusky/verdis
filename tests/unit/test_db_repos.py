"""Tests for database repository classes.

Covers ProjectRepository, SessionRepository, and memory repos
(EpisodicMemoryRepo, SemanticMemoryRepo, ProceduralMemoryRepo).
Also includes verify_db, cascade delete, and dedup boundary tests.
"""

from __future__ import annotations

import asyncio

import pytest

from verdis.db.engine import get_engine, get_session_factory, init_db, verify_db
from verdis.db.models import FileRecord, FindingRecord
from verdis.db.repos.memory_repo import (
    EpisodicMemoryRepo,
    ProceduralMemoryRepo,
    SemanticMemoryRepo,
)
from verdis.db.repos.project_repo import ProjectRepository
from verdis.db.repos.session_repo import SessionRepository
from verdis.db.repos.sqlite_store import SQLiteFindingsStore


def _setup_db(tmp_path):
    """Synchronously create an in-memory-like SQLite DB for testing."""
    db_path = tmp_path / "test.db"

    async def _init():
        engine = get_engine(db_path)
        await init_db(engine)
        factory = get_session_factory(engine)
        return engine, factory

    engine, factory = asyncio.run(_init())
    return engine, factory


# ---------------------------------------------------------------------------
# ProjectRepository
# ---------------------------------------------------------------------------


class TestProjectRepository:
    """Test CRUD operations on ProjectRepository."""

    def test_save_and_get_project(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = ProjectRepository(factory)

        async def _run():
            pid = await repo.save_project("myapp", "/home/user/myapp", language="python")
            project = await repo.get_project(pid)
            assert project is not None
            assert project["name"] == "myapp"
            assert project["path"] == "/home/user/myapp"
            assert project["language"] == "python"
            await engine.dispose()

        asyncio.run(_run())

    def test_save_project_upsert(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = ProjectRepository(factory)

        async def _run():
            pid1 = await repo.save_project("myapp", "/home/user/myapp", file_count=10)
            pid2 = await repo.save_project("myapp-v2", "/home/user/myapp", file_count=20)
            assert pid1 == pid2  # same path → update, not duplicate
            project = await repo.get_project(pid1)
            assert project["name"] == "myapp-v2"
            assert project["file_count"] == 20
            await engine.dispose()

        asyncio.run(_run())

    def test_get_project_by_path(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = ProjectRepository(factory)

        async def _run():
            await repo.save_project("myapp", "/some/path")
            project = await repo.get_project_by_path("/some/path")
            assert project is not None
            assert project["name"] == "myapp"

            missing = await repo.get_project_by_path("/nonexistent")
            assert missing is None
            await engine.dispose()

        asyncio.run(_run())

    def test_list_projects(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = ProjectRepository(factory)

        async def _run():
            await repo.save_project("proj-a", "/a")
            await repo.save_project("proj-b", "/b")
            projects = await repo.list_projects()
            assert len(projects) == 2
            names = {p["name"] for p in projects}
            assert names == {"proj-a", "proj-b"}
            await engine.dispose()

        asyncio.run(_run())

    def test_delete_project(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = ProjectRepository(factory)

        async def _run():
            pid = await repo.save_project("deleteme", "/delete")
            deleted = await repo.delete_project(pid)
            assert deleted is True
            project = await repo.get_project(pid)
            assert project is None
            # Deleting again should return False
            deleted2 = await repo.delete_project(pid)
            assert deleted2 is False
            await engine.dispose()

        asyncio.run(_run())

    def test_get_nonexistent_project(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = ProjectRepository(factory)

        async def _run():
            result = await repo.get_project("nonexistent-id")
            assert result is None
            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# SessionRepository
# ---------------------------------------------------------------------------


class TestSessionRepository:
    """Test CRUD operations on SessionRepository."""

    def test_create_and_get_session(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        sess_repo = SessionRepository(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            sid = await sess_repo.create_session(pid)
            session = await sess_repo.get_session(sid)
            assert session is not None
            assert session["project_id"] == pid
            assert session["status"] == "IN_PROGRESS"
            assert session["findings_count"] == 0
            await engine.dispose()

        asyncio.run(_run())

    def test_complete_session(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        sess_repo = SessionRepository(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            sid = await sess_repo.create_session(pid)
            await sess_repo.complete_session(sid, findings_count=5, duration_seconds=12.5)
            session = await sess_repo.get_session(sid)
            assert session["status"] == "COMPLETED"
            assert session["findings_count"] == 5
            assert session["duration_seconds"] == 12.5
            assert session["completed_at"] is not None
            await engine.dispose()

        asyncio.run(_run())

    def test_fail_session(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        sess_repo = SessionRepository(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            sid = await sess_repo.create_session(pid)
            await sess_repo.fail_session(sid, "Something went wrong")
            session = await sess_repo.get_session(sid)
            assert session["status"] == "FAILED"
            assert session["error_message"] == "Something went wrong"
            await engine.dispose()

        asyncio.run(_run())

    def test_list_sessions(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        sess_repo = SessionRepository(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            await sess_repo.create_session(pid)
            await sess_repo.create_session(pid)
            await sess_repo.create_session(pid)
            sessions = await sess_repo.list_sessions(pid, limit=2)
            assert len(sessions) == 2
            await engine.dispose()

        asyncio.run(_run())

    def test_get_nonexistent_session(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        sess_repo = SessionRepository(factory)

        async def _run():
            result = await sess_repo.get_session("nonexistent-id")
            assert result is None
            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# EpisodicMemoryRepo
# ---------------------------------------------------------------------------


class TestEpisodicMemoryRepo:
    """Test EpisodicMemoryRepo operations."""

    def test_save_and_get_by_session(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        sess_repo = SessionRepository(factory)
        mem_repo = EpisodicMemoryRepo(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            sid = await sess_repo.create_session(pid)
            mid = await mem_repo.save("security_agent", pid, sid, '{"insight": "found issue"}')
            assert mid is not None

            memories = await mem_repo.get_by_session(sid)
            assert len(memories) == 1
            assert memories[0]["agent_name"] == "security_agent"
            assert memories[0]["content"] == '{"insight": "found issue"}'
            await engine.dispose()

        asyncio.run(_run())

    def test_filter_by_agent_name(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        sess_repo = SessionRepository(factory)
        mem_repo = EpisodicMemoryRepo(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            sid = await sess_repo.create_session(pid)
            await mem_repo.save("agent_a", pid, sid, "data-a")
            await mem_repo.save("agent_b", pid, sid, "data-b")

            all_mems = await mem_repo.get_by_session(sid)
            assert len(all_mems) == 2

            filtered = await mem_repo.get_by_session(sid, agent_name="agent_a")
            assert len(filtered) == 1
            assert filtered[0]["agent_name"] == "agent_a"
            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# SemanticMemoryRepo
# ---------------------------------------------------------------------------


class TestSemanticMemoryRepo:
    """Test SemanticMemoryRepo operations."""

    def test_save_and_get(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        mem_repo = SemanticMemoryRepo(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            mid = await mem_repo.save("agent", pid, "pattern.sql_injection", "true")
            assert mid is not None

            value = await mem_repo.get("agent", pid, "pattern.sql_injection")
            assert value == "true"
            await engine.dispose()

        asyncio.run(_run())

    def test_upsert_overwrites(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        mem_repo = SemanticMemoryRepo(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            await mem_repo.save("agent", pid, "key1", "old")
            await mem_repo.save("agent", pid, "key1", "new")

            value = await mem_repo.get("agent", pid, "key1")
            assert value == "new"
            await engine.dispose()

        asyncio.run(_run())

    def test_get_all(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        mem_repo = SemanticMemoryRepo(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            await mem_repo.save("agent", pid, "k1", "v1")
            await mem_repo.save("agent", pid, "k2", "v2")

            all_mem = await mem_repo.get_all("agent", pid)
            assert all_mem == {"k1": "v1", "k2": "v2"}
            await engine.dispose()

        asyncio.run(_run())

    def test_get_missing_key(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        mem_repo = SemanticMemoryRepo(factory)

        async def _run():
            pid = await proj_repo.save_project("proj", "/proj")
            value = await mem_repo.get("agent", pid, "missing_key")
            assert value is None
            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# ProceduralMemoryRepo
# ---------------------------------------------------------------------------


class TestProceduralMemoryRepo:
    """Test ProceduralMemoryRepo operations."""

    def test_save_and_get_by_agent(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        mem_repo = ProceduralMemoryRepo(factory)

        async def _run():
            mid = await mem_repo.save("agent", "review_workflow", '["step1","step2"]')
            assert mid is not None

            workflows = await mem_repo.get_by_agent("agent")
            assert len(workflows) == 1
            assert workflows[0]["workflow_name"] == "review_workflow"
            assert workflows[0]["steps"] == '["step1","step2"]'
            await engine.dispose()

        asyncio.run(_run())

    def test_update_success_rate(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        mem_repo = ProceduralMemoryRepo(factory)

        async def _run():
            mid = await mem_repo.save("agent", "wf", "[]", success_rate=0.5)
            await mem_repo.update_success_rate(mid, 0.9)

            workflows = await mem_repo.get_by_agent("agent")
            assert len(workflows) == 1
            assert workflows[0]["success_rate"] == 0.9
            assert workflows[0]["last_used_at"] is not None
            await engine.dispose()

        asyncio.run(_run())

    def test_get_by_agent_empty(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        mem_repo = ProceduralMemoryRepo(factory)

        async def _run():
            workflows = await mem_repo.get_by_agent("nonexistent_agent")
            assert workflows == []
            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# verify_db (TEST-01)
# ---------------------------------------------------------------------------


class TestVerifyDb:
    """Test the verify_db() health-check function."""

    def test_healthy_db_returns_true(self, tmp_path):
        engine, _factory = _setup_db(tmp_path)

        async def _run():
            result = await verify_db(engine)
            assert result is True
            await engine.dispose()

        asyncio.run(_run())

    def test_verify_db_checks_wal_and_fk(self, tmp_path):
        """verify_db returns True when WAL mode and FK constraints are active."""
        engine, _factory = _setup_db(tmp_path)

        async def _run():
            result = await verify_db(engine)
            assert result is True
            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# Cascade delete (TEST-04)
# ---------------------------------------------------------------------------


class TestCascadeDelete:
    """Test that deleting a project cascades to related records."""

    def test_delete_project_cascades_to_files_and_findings(self, tmp_path):
        """Deleting a project should remove its files and their findings."""
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        store = SQLiteFindingsStore(factory)

        async def _run():
            from sqlalchemy import func, select

            # Create project + session + findings
            pid = await proj_repo.save_project("cascade-proj", "/cascade/proj")
            sess_repo = SessionRepository(factory)
            sid = await sess_repo.create_session(pid)

            findings = [
                {
                    "file_path": "src/a.py",
                    "rule_id": "SEC001",
                    "severity": "HIGH",
                    "confidence": "Likely",
                    "title": "Issue A",
                    "fingerprint": "fp_cascade_a",
                    "line_start": 1,
                    "line_end": 5,
                },
                {
                    "file_path": "src/b.py",
                    "rule_id": "SEC002",
                    "severity": "MEDIUM",
                    "confidence": "Possible",
                    "title": "Issue B",
                    "fingerprint": "fp_cascade_b",
                    "line_start": 10,
                    "line_end": 15,
                },
            ]
            saved = await store.save_findings(pid, sid, findings)
            assert saved == 2

            # Verify findings exist
            stats = await store.get_statistics(pid)
            assert stats.total_count == 2

            # Delete project
            deleted = await proj_repo.delete_project(pid)
            assert deleted is True

            # Verify cascade: files and findings should be gone
            async with factory() as session:
                file_count = await session.execute(
                    select(func.count())
                    .select_from(FileRecord)
                    .where(
                        FileRecord.project_id == pid,
                    ),
                )
                assert file_count.scalar() == 0

                finding_count = await session.execute(
                    select(func.count()).select_from(FindingRecord),
                )
                assert finding_count.scalar() == 0

            await engine.dispose()

        asyncio.run(_run())

    def test_delete_nonexistent_project_returns_false(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)

        async def _run():
            result = await proj_repo.delete_project("nonexistent-id")
            assert result is False
            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# Dedup boundary (TEST-03)
# ---------------------------------------------------------------------------


class TestDedupBoundary:
    """Test fingerprint deduplication window boundary conditions."""

    def test_same_fingerprint_within_window_is_skipped(self, tmp_path):
        """A finding with the same fingerprint within 7 days is deduplicated."""
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        store = SQLiteFindingsStore(factory)

        async def _run():
            pid = await proj_repo.save_project("dedup-proj", "/dedup/proj")
            sess_repo = SessionRepository(factory)
            sid = await sess_repo.create_session(pid)

            finding = {
                "file_path": "src/x.py",
                "rule_id": "DUP001",
                "severity": "LOW",
                "confidence": "Possible",
                "title": "Dup Test",
                "fingerprint": "fp_dedup_test",
                "line_start": 1,
                "line_end": 2,
            }

            # First save: should succeed
            count1 = await store.save_findings(pid, sid, [finding])
            assert count1 == 1

            # Second save with same fingerprint: should be skipped
            sid2 = await sess_repo.create_session(pid)
            count2 = await store.save_findings(pid, sid2, [finding])
            assert count2 == 0

            await engine.dispose()

        asyncio.run(_run())

    def test_different_fingerprints_are_not_deduped(self, tmp_path):
        """Findings with different fingerprints are saved independently."""
        engine, factory = _setup_db(tmp_path)
        proj_repo = ProjectRepository(factory)
        store = SQLiteFindingsStore(factory)

        async def _run():
            pid = await proj_repo.save_project("dedup2", "/dedup2")
            sess_repo = SessionRepository(factory)
            sid = await sess_repo.create_session(pid)

            findings = [
                {
                    "file_path": "src/y.py",
                    "rule_id": "DUP002",
                    "severity": "MEDIUM",
                    "title": "Finding 1",
                    "fingerprint": "fp_unique_1",
                    "line_start": 1,
                    "line_end": 2,
                },
                {
                    "file_path": "src/y.py",
                    "rule_id": "DUP003",
                    "severity": "MEDIUM",
                    "title": "Finding 2",
                    "fingerprint": "fp_unique_2",
                    "line_start": 3,
                    "line_end": 4,
                },
            ]

            count = await store.save_findings(pid, sid, findings)
            assert count == 2

            await engine.dispose()

        asyncio.run(_run())


# ---------------------------------------------------------------------------
# Error sanitization (SessionRepository)
# ---------------------------------------------------------------------------


class TestErrorSanitization:
    """Test that error messages are properly sanitized before storage."""

    def test_sanitize_error_redacts_tokens(self):
        result = SessionRepository._sanitize_error("Failed: token=abc123secret")
        assert "abc123secret" not in result
        assert "***REDACTED***" in result

    def test_sanitize_error_redacts_passwords(self):
        result = SessionRepository._sanitize_error("password: mysecretpass123")
        assert "mysecretpass123" not in result
        assert "***REDACTED***" in result

    def test_sanitize_error_truncates_long_messages(self):
        long_msg = "x" * 1000
        result = SessionRepository._sanitize_error(long_msg, max_len=500)
        assert len(result) == 500

    def test_sanitize_error_preserves_safe_messages(self):
        safe_msg = "Connection timeout after 30 seconds"
        result = SessionRepository._sanitize_error(safe_msg)
        assert result == safe_msg


# ---------------------------------------------------------------------------
# Memory size validation
# ---------------------------------------------------------------------------


class TestMemorySizeValidation:
    """Test that memory repos enforce size limits."""

    def test_episodic_memory_rejects_oversized_content(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = EpisodicMemoryRepo(factory)

        async def _run():
            proj_repo = ProjectRepository(factory)
            pid = await proj_repo.save_project("mem-proj", "/mem/proj")
            sess_repo = SessionRepository(factory)
            sid = await sess_repo.create_session(pid)

            oversized = "x" * 1_000_001
            with pytest.raises(ValueError, match="exceeds"):
                await repo.save("agent", pid, sid, oversized)
            await engine.dispose()

        asyncio.run(_run())

    def test_semantic_memory_rejects_oversized_value(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = SemanticMemoryRepo(factory)

        async def _run():
            proj_repo = ProjectRepository(factory)
            pid = await proj_repo.save_project("mem-proj2", "/mem/proj2")

            oversized = "x" * 1_000_001
            with pytest.raises(ValueError, match="exceeds"):
                await repo.save("agent", pid, "key", oversized)
            await engine.dispose()

        asyncio.run(_run())

    def test_procedural_memory_rejects_oversized_steps(self, tmp_path):
        engine, factory = _setup_db(tmp_path)
        repo = ProceduralMemoryRepo(factory)

        async def _run():
            oversized = "x" * 1_000_001
            with pytest.raises(ValueError, match="exceed"):
                await repo.save("agent", "wf", oversized)
            await engine.dispose()

        asyncio.run(_run())
