"""Tests for SQLAlchemy ORM models."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from verdis.db.models import (
    AnalysisSession,
    Base,
    Confidence,
    FileRecord,
    FindingRecord,
    FindingState,
    Project,
    SessionStatus,
    Severity,
)


@pytest.fixture()
async def engine():
    """Create an in-memory SQLite engine for testing."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture()
async def session(engine):
    """Create a session bound to the in-memory engine."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


class TestTableCreation:
    """Verify all 13 tables are created."""

    @pytest.mark.asyncio()
    async def test_all_tables_exist(self, engine):
        async with engine.connect() as conn:
            tables = await conn.run_sync(
                lambda sync_conn: inspect(sync_conn).get_table_names(),
            )
        expected = {
            "projects",
            "files",
            "findings",
            "finding_state_transitions",
            "finding_evidence",
            "finding_duplicates",
            "analysis_sessions",
            "episodic_memory",
            "semantic_memory",
            "procedural_memory",
            "user_prefs",
            "schedules",
            "change_log",
        }
        assert expected.issubset(set(tables))

    @pytest.mark.asyncio()
    async def test_exactly_13_tables(self, engine):
        async with engine.connect() as conn:
            tables = await conn.run_sync(
                lambda sync_conn: inspect(sync_conn).get_table_names(),
            )
        assert len(tables) == 13


class TestProjectModel:
    """Test Project model instantiation."""

    @pytest.mark.asyncio()
    async def test_create_project(self, session):
        project = Project(name="test-project", path="/home/user/code")
        session.add(project)
        await session.commit()

        assert project.id is not None
        assert len(project.id) == 36  # UUID format
        assert project.name == "test-project"
        assert project.language == "unknown"
        assert project.file_count == 0

    @pytest.mark.asyncio()
    async def test_project_has_timestamps(self, session):
        project = Project(name="ts-test", path="/ts")
        session.add(project)
        await session.commit()

        assert project.created_at is not None
        assert project.updated_at is not None


class TestFileRecordModel:
    """Test FileRecord model with project relationship."""

    @pytest.mark.asyncio()
    async def test_create_file_with_project(self, session):
        project = Project(name="proj", path="/proj")
        session.add(project)
        await session.flush()

        file_rec = FileRecord(
            project_id=project.id,
            file_path="src/main.py",
            sha256_hash="abc123",
            language="Python",
            line_count=100,
        )
        session.add(file_rec)
        await session.commit()

        assert file_rec.id is not None
        assert file_rec.project_id == project.id


class TestFindingRecordModel:
    """Test FindingRecord model."""

    @pytest.mark.asyncio()
    async def test_create_finding(self, session):
        project = Project(name="p", path="/p")
        session.add(project)
        await session.flush()

        file_rec = FileRecord(project_id=project.id, file_path="test.py")
        session.add(file_rec)
        await session.flush()

        finding = FindingRecord(
            file_id=file_rec.id,
            rule_id="SEC001",
            severity=Severity.HIGH,
            confidence=Confidence.LIKELY,
            title="SQL Injection",
            description="User input not sanitized",
            agent_name="security_reviewer",
        )
        session.add(finding)
        await session.commit()

        assert finding.id is not None
        assert finding.current_state == FindingState.NEW
        assert finding.severity == Severity.HIGH

    @pytest.mark.asyncio()
    async def test_finding_defaults(self, session):
        project = Project(name="p", path="/p2")
        session.add(project)
        await session.flush()
        file_rec = FileRecord(project_id=project.id, file_path="t.py")
        session.add(file_rec)
        await session.flush()

        finding = FindingRecord(
            file_id=file_rec.id,
            rule_id="GEN001",
            severity=Severity.MEDIUM,
            confidence=Confidence.POSSIBLE,
            title="Test",
        )
        session.add(finding)
        await session.commit()

        assert finding.current_state == FindingState.NEW
        assert finding.line_start == 0
        assert finding.agent_name == "unknown"


class TestEnums:
    """Test enum values."""

    def test_severity_values(self):
        assert set(Severity) == {
            Severity.CRITICAL,
            Severity.HIGH,
            Severity.MEDIUM,
            Severity.LOW,
            Severity.INFO,
        }

    def test_confidence_values(self):
        assert set(Confidence) == {
            Confidence.VERIFIED,
            Confidence.LIKELY,
            Confidence.POSSIBLE,
            Confidence.UNCERTAIN,
        }

    def test_finding_state_values(self):
        assert len(FindingState) == 10  # Added DISMISSED, FALSE_POSITIVE, WONT_FIX in Sprint 8a

    def test_session_status_values(self):
        assert set(SessionStatus) == {
            SessionStatus.IN_PROGRESS,
            SessionStatus.COMPLETED,
            SessionStatus.FAILED,
        }


class TestAnalysisSessionModel:
    """Test AnalysisSession model."""

    @pytest.mark.asyncio()
    async def test_create_session(self, session):
        project = Project(name="p", path="/p3")
        session.add(project)
        await session.flush()

        analysis = AnalysisSession(project_id=project.id)
        session.add(analysis)
        await session.commit()

        assert analysis.id is not None
        assert analysis.status == SessionStatus.IN_PROGRESS
        assert analysis.findings_count == 0


class TestFindingRecordConsensusColumns:
    """Verify agents_found_by and consensus columns on FindingRecord."""

    @pytest.mark.asyncio()
    async def test_finding_record_agents_found_by_column(self, engine):
        """Check that FindingRecord has an agents_found_by column in the DB."""
        async with engine.connect() as conn:
            columns = await conn.run_sync(
                lambda sync_conn: {c["name"] for c in inspect(sync_conn).get_columns("findings")},
            )
        assert "agents_found_by" in columns

    @pytest.mark.asyncio()
    async def test_finding_record_consensus_column(self, engine):
        """Check that FindingRecord has a consensus column in the DB."""
        async with engine.connect() as conn:
            columns = await conn.run_sync(
                lambda sync_conn: {c["name"] for c in inspect(sync_conn).get_columns("findings")},
            )
        assert "consensus" in columns

    @pytest.mark.asyncio()
    async def test_finding_record_defaults(self, session):
        """Verify default values for agents_found_by and consensus."""
        project = Project(name="p", path="/p_defaults")
        session.add(project)
        await session.flush()
        file_rec = FileRecord(project_id=project.id, file_path="defaults.py")
        session.add(file_rec)
        await session.flush()

        finding = FindingRecord(
            file_id=file_rec.id,
            rule_id="GEN001",
            severity=Severity.LOW,
            confidence=Confidence.POSSIBLE,
            title="Default test",
        )
        session.add(finding)
        await session.commit()

        assert finding.agents_found_by == ""
        assert finding.consensus is False
