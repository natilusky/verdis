"""Tests for SQLiteFindingsStore."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from verdis.db.models import (
    AnalysisSession,
    Base,
    FileRecord,
    Project,
    Severity,
)
from verdis.db.repos.sqlite_store import SQLiteFindingsStore


@pytest.fixture
async def engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
def store(session_factory):
    return SQLiteFindingsStore(session_factory)


@pytest.fixture
async def project_id(session_factory):
    """Create a test project and return its ID."""
    async with session_factory() as session:
        project = Project(name="test-proj", path="/test/proj")
        session.add(project)
        await session.commit()
        return project.id


@pytest.fixture
async def analysis_session_id(session_factory, project_id):
    """Create a test analysis session and return its ID."""
    async with session_factory() as session:
        analysis = AnalysisSession(project_id=project_id)
        session.add(analysis)
        await session.commit()
        return analysis.id


def _sample_finding(**overrides):
    """Build a sample finding dict."""
    base = {
        "file_path": "src/main.py",
        "rule_id": "SEC001",
        "severity": "HIGH",
        "confidence": "Likely",
        "title": "SQL Injection Risk",
        "description": "User input not sanitized",
        "evidence": "query = f'SELECT * FROM {user_input}'",
        "suggestion": "Use parameterized queries",
        "agent_name": "security_reviewer",
        "line_start": 10,
        "line_end": 12,
        "fingerprint": "abc123def456",
    }
    base.update(overrides)
    return base


class TestSaveFindings:
    """Test save_findings()."""

    @pytest.mark.asyncio
    async def test_saves_new_finding(self, store, project_id, analysis_session_id):
        count = await store.save_findings(
            project_id,
            analysis_session_id,
            [_sample_finding()],
        )
        assert count == 1

    @pytest.mark.asyncio
    async def test_saves_multiple_findings(self, store, project_id, analysis_session_id):
        findings = [
            _sample_finding(fingerprint="fp1", title="Finding 1"),
            _sample_finding(fingerprint="fp2", title="Finding 2"),
            _sample_finding(fingerprint="fp3", title="Finding 3"),
        ]
        count = await store.save_findings(
            project_id,
            analysis_session_id,
            findings,
        )
        assert count == 3

    @pytest.mark.asyncio
    async def test_deduplicates_by_fingerprint(self, store, project_id, analysis_session_id):
        finding = _sample_finding(fingerprint="same_fp")
        await store.save_findings(project_id, analysis_session_id, [finding])
        count = await store.save_findings(project_id, analysis_session_id, [finding])
        assert count == 0  # Duplicate skipped

    @pytest.mark.asyncio
    async def test_creates_file_record(
        self,
        store,
        session_factory,
        project_id,
        analysis_session_id,
    ):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [_sample_finding(file_path="new_file.py")],
        )
        async with session_factory() as session:
            from sqlalchemy import select

            result = await session.execute(
                select(FileRecord).where(FileRecord.file_path == "new_file.py"),
            )
            file_rec = result.scalar_one_or_none()
            assert file_rec is not None

    @pytest.mark.asyncio
    async def test_handles_invalid_severity(self, store, project_id, analysis_session_id):
        finding = _sample_finding(severity="BOGUS")
        count = await store.save_findings(
            project_id,
            analysis_session_id,
            [finding],
        )
        assert count == 1  # Falls back to MEDIUM


class TestGetProjectFindings:
    """Test get_project_findings()."""

    @pytest.mark.asyncio
    async def test_returns_saved_findings(self, store, project_id, analysis_session_id):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [_sample_finding()],
        )
        findings = await store.get_project_findings(project_id)
        assert len(findings) == 1
        assert findings[0].title == "SQL Injection Risk"

    @pytest.mark.asyncio
    async def test_filter_by_severity(self, store, project_id, analysis_session_id):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [
                _sample_finding(fingerprint="fp1", severity="HIGH"),
                _sample_finding(fingerprint="fp2", severity="LOW"),
            ],
        )
        from verdis.db.repos.base import FindingsFilter

        findings = await store.get_project_findings(
            project_id,
            FindingsFilter(severity=Severity.HIGH),
        )
        assert len(findings) == 1
        assert findings[0].severity == "HIGH"

    @pytest.mark.asyncio
    async def test_empty_project_returns_empty(self, store, project_id):
        findings = await store.get_project_findings(project_id)
        assert findings == []

    @pytest.mark.asyncio
    async def test_ordered_by_severity_then_date(self, store, project_id, analysis_session_id):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [
                _sample_finding(fingerprint="fp1", severity="LOW", title="Low"),
                _sample_finding(fingerprint="fp2", severity="CRITICAL", title="Critical"),
                _sample_finding(fingerprint="fp3", severity="HIGH", title="High"),
            ],
        )
        findings = await store.get_project_findings(project_id)
        severities = [f.severity for f in findings]
        assert severities == ["CRITICAL", "HIGH", "LOW"]


class TestGetFinding:
    """Test get_finding()."""

    @pytest.mark.asyncio
    async def test_returns_full_detail(
        self,
        store,
        session_factory,
        project_id,
        analysis_session_id,
    ):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [_sample_finding()],
        )
        # Get the finding ID
        findings = await store.get_project_findings(project_id)
        detail = await store.get_finding(findings[0].id)
        assert detail is not None
        assert detail["title"] == "SQL Injection Risk"
        assert detail["description"] == "User input not sanitized"
        assert "state_transitions" in detail
        assert "evidence_records" in detail

    @pytest.mark.asyncio
    async def test_returns_none_for_missing(self, store):
        result = await store.get_finding("nonexistent-id")
        assert result is None


class TestUpdateFindingState:
    """Test update_finding_state()."""

    @pytest.mark.asyncio
    async def test_valid_transition(self, store, project_id, analysis_session_id):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [_sample_finding()],
        )
        findings = await store.get_project_findings(project_id)
        finding_id = findings[0].id

        await store.update_finding_state(finding_id, "REVIEWED", reason="Looks good")

        detail = await store.get_finding(finding_id)
        assert detail["current_state"] == "REVIEWED"
        assert len(detail["state_transitions"]) == 1

    @pytest.mark.asyncio
    async def test_invalid_transition_raises(self, store, project_id, analysis_session_id):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [_sample_finding()],
        )
        findings = await store.get_project_findings(project_id)
        finding_id = findings[0].id

        with pytest.raises(ValueError, match="Invalid transition"):
            await store.update_finding_state(finding_id, "CLOSED")

    @pytest.mark.asyncio
    async def test_missing_finding_raises(self, store):
        with pytest.raises(ValueError, match="Finding not found"):
            await store.update_finding_state("nonexistent", "REVIEWED")


class TestGetStatistics:
    """Test get_statistics()."""

    @pytest.mark.asyncio
    async def test_empty_statistics(self, store, project_id):
        stats = await store.get_statistics(project_id)
        assert stats.total_count == 0
        assert stats.by_severity == {}

    @pytest.mark.asyncio
    async def test_counts_by_severity(self, store, project_id, analysis_session_id):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [
                _sample_finding(fingerprint="fp1", severity="HIGH"),
                _sample_finding(fingerprint="fp2", severity="HIGH"),
                _sample_finding(fingerprint="fp3", severity="LOW"),
            ],
        )
        stats = await store.get_statistics(project_id)
        assert stats.total_count == 3
        assert stats.by_severity["HIGH"] == 2
        assert stats.by_severity["LOW"] == 1


class TestDeleteFindings:
    """Test delete_project_findings()."""

    @pytest.mark.asyncio
    async def test_deletes_all(self, store, project_id, analysis_session_id):
        await store.save_findings(
            project_id,
            analysis_session_id,
            [
                _sample_finding(fingerprint="fp1"),
                _sample_finding(fingerprint="fp2"),
            ],
        )
        deleted = await store.delete_project_findings(project_id)
        assert deleted == 2

        findings = await store.get_project_findings(project_id)
        assert findings == []


class TestSaveFindingsConsensus:
    """Test consensus fields round-trip through the store."""

    @pytest.mark.asyncio
    async def test_save_findings_with_consensus_fields(
        self,
        store,
        session_factory,
        project_id,
        analysis_session_id,
    ):
        """Save a finding with agents_found_by and consensus, then verify persistence."""
        finding = _sample_finding(
            fingerprint="consensus_fp",
            agents_found_by=["cto", "secops"],
            consensus=True,
        )
        count = await store.save_findings(
            project_id,
            analysis_session_id,
            [finding],
        )
        assert count == 1

        # Query back from DB and check the columns
        async with session_factory() as session:
            from sqlalchemy import select

            from verdis.db.models import FindingRecord

            result = await session.execute(
                select(FindingRecord).where(
                    FindingRecord.fingerprint == "consensus_fp",
                ),
            )
            record = result.scalar_one()
            assert record.agents_found_by == "cto,secops"
            assert record.consensus is True
