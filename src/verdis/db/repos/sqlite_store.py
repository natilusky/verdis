# pyright: reportReturnType=false, reportArgumentType=false, reportCallIssue=false, reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false, reportUnknownArgumentType=false
"""SQLite implementation of the FindingsStore interface."""

from __future__ import annotations

import json as json_mod
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import case, delete, func, select, text

from verdis.db.constants import (
    DEDUP_WINDOW_DAYS,
    DEFAULT_AGENT_NAME,
    DEFAULT_FILE_PATH,
    DEFAULT_RULE_ID,
)
from verdis.db.engine import get_session
from verdis.db.models import (
    ChangeLog,
    Confidence,
    FileRecord,
    FindingDuplicate,
    FindingEvidence,
    FindingRecord,
    FindingState,
    FindingStateTransition,
    Severity,
)
from verdis.db.repos.base import (
    FindingsFilter,
    FindingsStatistics,
    FindingsStore,
    FindingSummary,
)
from verdis.db.validation.state_machine import validate_transition

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = structlog.get_logger(__name__)


class SQLiteFindingsStore(FindingsStore):
    """SQLite-backed implementation of FindingsStore using async SQLAlchemy."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save_findings(
        self,
        project_id: str,
        session_id: str,
        findings: list[dict],
    ) -> int:
        """Save findings, deduplicating by fingerprint within a 7-day window."""
        saved_count = 0
        async with get_session(self._session_factory) as session:
            # Acquire exclusive write lock (TOCTOU fix)
            await session.execute(text("BEGIN IMMEDIATE"))

            # Batch load all existing files and recent fingerprints
            file_records_stmt = select(FileRecord.file_path, FileRecord.id).where(
                FileRecord.project_id == project_id
            )
            file_rows = await session.execute(file_records_stmt)
            files_by_path = dict(file_rows.all())

            cutoff = datetime.now(tz=UTC) - timedelta(days=DEDUP_WINDOW_DAYS)
            dup_fp_stmt = (
                select(FindingRecord.fingerprint)
                .join(FileRecord, FindingRecord.file_id == FileRecord.id)
                .where(
                    FileRecord.project_id == project_id,
                    FindingRecord.created_at >= cutoff,
                )
            )
            dup_rows = await session.execute(dup_fp_stmt)
            recent_fingerprints = {fp for (fp,) in dup_rows.all()}

            for finding_dict in findings:
                file_path = finding_dict.get("file_path", DEFAULT_FILE_PATH)
                fingerprint = finding_dict.get("fingerprint", "")

                # Check for duplicates by fingerprint (in-memory lookup)
                if fingerprint and fingerprint in recent_fingerprints:
                    logger.debug(
                        "finding_duplicate_skipped",
                        fingerprint=fingerprint[:16],
                        file_path=file_path,
                    )
                    continue

                # Get or create FileRecord (with cache)
                if file_path in files_by_path:
                    file_id = files_by_path[file_path]
                else:
                    file_record = FileRecord(
                        project_id=project_id,
                        file_path=file_path,
                    )
                    session.add(file_record)
                    await session.flush()
                    file_id = file_record.id
                    files_by_path[file_path] = file_id

                # Create finding record
                try:
                    severity = Severity(finding_dict.get("severity", "MEDIUM"))
                except ValueError:
                    severity = Severity.MEDIUM

                try:
                    confidence = Confidence(finding_dict.get("confidence", "Possible"))
                except ValueError:
                    confidence = Confidence.POSSIBLE

                # Serialize agents_found_by list to comma-separated string
                agents_found_by_raw = finding_dict.get("agents_found_by", [])
                if isinstance(agents_found_by_raw, list):
                    agents_found_by_str = ",".join(agents_found_by_raw)
                else:
                    agents_found_by_str = str(agents_found_by_raw)

                finding = FindingRecord(
                    file_id=file_id,
                    session_id=session_id,
                    rule_id=finding_dict.get("rule_id", DEFAULT_RULE_ID),
                    severity=severity,
                    confidence=confidence,
                    title=finding_dict.get("title", "Untitled"),
                    description=finding_dict.get("description", ""),
                    evidence=finding_dict.get("evidence", ""),
                    suggestion=finding_dict.get("suggestion", ""),
                    agent_name=finding_dict.get("agent_name", DEFAULT_AGENT_NAME),
                    line_start=finding_dict.get("line_start", 0),
                    line_end=finding_dict.get("line_end", 0),
                    fingerprint=fingerprint,
                    agents_found_by=agents_found_by_str,
                    consensus=bool(finding_dict.get("consensus", False)),
                )
                session.add(finding)

                # Add evidence if code_snippet exists
                code_snippet = finding_dict.get("code_snippet", "")
                if code_snippet:
                    evidence = FindingEvidence(
                        finding_id=finding.id,
                        code_snippet=code_snippet,
                        start_line=finding_dict.get("line_start", 0),
                        end_line=finding_dict.get("line_end", 0),
                    )
                    session.add(evidence)

                # Log to change log
                changelog = ChangeLog(
                    project_id=project_id,
                    finding_id=finding.id,
                    action="finding_created",
                    details=json_mod.dumps(
                        {
                            "rule_id": finding.rule_id,
                            "severity": finding.severity.value,
                        }
                    ),
                )
                session.add(changelog)

                saved_count += 1

        logger.info(
            "findings_saved",
            project_id=project_id,
            session_id=session_id,
            saved=saved_count,
            total=len(findings),
            skipped_duplicates=len(findings) - saved_count,
        )
        return saved_count

    async def get_project_findings(
        self,
        project_id: str,
        filters: FindingsFilter | None = None,
    ) -> list[FindingSummary]:
        """Query findings with optional filters, ordered by severity then recency."""
        if filters is None:
            filters = FindingsFilter()

        async with get_session(self._session_factory) as session:
            # Column projection: select only fields needed for FindingSummary
            stmt = (
                select(
                    FindingRecord.id,
                    FindingRecord.rule_id,
                    FindingRecord.severity,
                    FindingRecord.confidence,
                    FindingRecord.title,
                    FileRecord.file_path,
                    FindingRecord.line_start,
                    FindingRecord.line_end,
                    FindingRecord.agent_name,
                    FindingRecord.current_state,
                    FindingRecord.created_at,
                )
                .join(FileRecord, FindingRecord.file_id == FileRecord.id)
                .where(FileRecord.project_id == project_id)
            )

            if filters.severity is not None:
                stmt = stmt.where(FindingRecord.severity == filters.severity)
            if filters.state is not None:
                stmt = stmt.where(FindingRecord.current_state == filters.state)
            if filters.since_date is not None:
                stmt = stmt.where(FindingRecord.created_at >= filters.since_date)
            if filters.agent_name is not None:
                stmt = stmt.where(FindingRecord.agent_name == filters.agent_name)
            if filters.file_path is not None:
                stmt = stmt.where(FileRecord.file_path.contains(filters.file_path))

            # Order: severity DESC (CRITICAL first), then newest first
            severity_order = case(
                (FindingRecord.severity == Severity.CRITICAL, 0),
                (FindingRecord.severity == Severity.HIGH, 1),
                (FindingRecord.severity == Severity.MEDIUM, 2),
                (FindingRecord.severity == Severity.LOW, 3),
                (FindingRecord.severity == Severity.INFO, 4),
                else_=5,
            )
            stmt = stmt.order_by(severity_order, FindingRecord.created_at.desc())
            stmt = stmt.limit(filters.limit).offset(filters.offset)

            result = await session.execute(stmt)
            rows = result.all()

            return [
                FindingSummary(
                    id=row[0],
                    rule_id=row[1],
                    severity=row[2].value,
                    confidence=row[3].value,
                    title=row[4],
                    file_path=row[5],
                    line_start=row[6],
                    line_end=row[7],
                    agent_name=row[8],
                    current_state=row[9].value,
                    created_at=row[10],
                )
                for row in rows
            ]

    async def get_finding(self, finding_id: str) -> dict | None:
        """Get full details for a single finding including evidence and transitions."""
        async with get_session(self._session_factory) as session:
            stmt = (
                select(FindingRecord, FileRecord.file_path)
                .join(FileRecord, FindingRecord.file_id == FileRecord.id)
                .where(FindingRecord.id == finding_id)
            )
            result = await session.execute(stmt)
            row = result.one_or_none()
            if row is None:
                return None

            finding, file_path = row

            # Get evidence records
            ev_stmt = select(FindingEvidence).where(
                FindingEvidence.finding_id == finding_id,
            )
            ev_result = await session.execute(ev_stmt)
            evidences = ev_result.scalars().all()

            # Get state transitions
            tr_stmt = (
                select(FindingStateTransition)
                .where(FindingStateTransition.finding_id == finding_id)
                .order_by(FindingStateTransition.transitioned_at)
            )
            tr_result = await session.execute(tr_stmt)
            transitions = tr_result.scalars().all()

            return {
                "id": finding.id,
                "rule_id": finding.rule_id,
                "severity": finding.severity.value,
                "confidence": finding.confidence.value,
                "title": finding.title,
                "description": finding.description,
                "evidence": finding.evidence,
                "suggestion": finding.suggestion,
                "agent_name": finding.agent_name,
                "file_path": file_path,
                "line_start": finding.line_start,
                "line_end": finding.line_end,
                "fingerprint": finding.fingerprint,
                "current_state": finding.current_state.value,
                "created_at": finding.created_at.isoformat(),
                "updated_at": finding.updated_at.isoformat(),
                "evidence_records": [
                    {
                        "code_snippet": e.code_snippet,
                        "start_line": e.start_line,
                        "end_line": e.end_line,
                        "context_before": e.context_before,
                        "context_after": e.context_after,
                    }
                    for e in evidences
                ],
                "state_transitions": [
                    {
                        "from_state": t.from_state.value,
                        "to_state": t.to_state.value,
                        "reason": t.reason,
                        "transitioned_at": t.transitioned_at.isoformat(),
                    }
                    for t in transitions
                ],
            }

    async def update_finding_state(
        self,
        finding_id: str,
        new_state: str,
        reason: str = "",
    ) -> None:
        """Transition a finding to a new state with validation."""
        async with get_session(self._session_factory) as session:
            stmt = select(FindingRecord).where(FindingRecord.id == finding_id)
            result = await session.execute(stmt)
            finding = result.scalar_one_or_none()
            if finding is None:
                msg = f"Finding not found: {finding_id}"
                raise ValueError(msg)

            target_state = FindingState(new_state)
            if not validate_transition(finding.current_state, target_state):
                msg = f"Invalid transition: {finding.current_state.value} → {target_state.value}"
                raise ValueError(msg)

            # Create transition record
            transition = FindingStateTransition(
                finding_id=finding_id,
                from_state=finding.current_state,
                to_state=target_state,
                reason=reason,
            )
            session.add(transition)

            # Update finding state
            finding.current_state = target_state

            # Log to change log
            changelog = ChangeLog(
                project_id=(
                    await session.execute(
                        select(FileRecord.project_id).where(
                            FileRecord.id == finding.file_id,
                        ),
                    )
                ).scalar_one(),
                finding_id=finding_id,
                action="state_changed",
                details=json_mod.dumps(
                    {
                        "from": transition.from_state.value,
                        "to": target_state.value,
                        "reason": reason,
                    }
                ),
            )
            session.add(changelog)

        logger.info(
            "finding_state_updated",
            finding_id=finding_id,
            from_state=transition.from_state.value,
            to_state=target_state.value,
        )

    async def delete_project_findings(
        self,
        project_id: str,
        before_date: datetime | None = None,
    ) -> int:
        """Delete findings for a project, optionally before a cutoff date."""
        async with get_session(self._session_factory) as session:
            # Get file IDs for the project
            file_ids_stmt = select(FileRecord.id).where(
                FileRecord.project_id == project_id,
            )

            stmt = delete(FindingRecord).where(
                FindingRecord.file_id.in_(file_ids_stmt),
            )
            if before_date is not None:
                stmt = stmt.where(FindingRecord.created_at < before_date)

            result = await session.execute(stmt)
            count = result.rowcount

        logger.info("findings_deleted", project_id=project_id, count=count)
        return count

    async def get_statistics(self, project_id: str) -> FindingsStatistics:
        """Get aggregated statistics for a project's findings."""
        async with get_session(self._session_factory) as session:
            # Combined query for counts by severity and state
            stmt = (
                select(
                    FindingRecord.severity,
                    FindingRecord.current_state,
                    FindingRecord.agent_name,
                    func.count().label("cnt"),
                )
                .join(FileRecord, FindingRecord.file_id == FileRecord.id)
                .where(FileRecord.project_id == project_id)
                .group_by(
                    FindingRecord.severity,
                    FindingRecord.current_state,
                    FindingRecord.agent_name,
                )
            )
            rows = (await session.execute(stmt)).all()

            total = 0
            by_severity = {}
            by_state = {}
            by_agent = {}

            for severity, state, agent_name, count in rows:
                total += count
                sev_key = severity.value
                state_key = state.value
                by_severity[sev_key] = by_severity.get(sev_key, 0) + count
                by_state[state_key] = by_state.get(state_key, 0) + count
                by_agent[agent_name] = by_agent.get(agent_name, 0) + count

            return FindingsStatistics(
                total_count=total,
                by_severity=by_severity,
                by_state=by_state,
                by_agent=by_agent,
                fixed_count=by_state.get("FIXED", 0),
                closed_count=by_state.get("CLOSED", 0),
            )

    async def get_duplicates(self, finding_id: str) -> list[FindingSummary]:
        """Get findings that are marked as duplicates of the given finding."""
        async with get_session(self._session_factory) as session:
            dup_ids_stmt = select(FindingDuplicate.duplicate_finding_id).where(
                FindingDuplicate.primary_finding_id == finding_id,
            )
            stmt = (
                select(FindingRecord, FileRecord.file_path)
                .join(FileRecord, FindingRecord.file_id == FileRecord.id)
                .where(FindingRecord.id.in_(dup_ids_stmt))
            )
            result = await session.execute(stmt)
            rows = result.all()

            return [
                FindingSummary(
                    id=finding.id,
                    rule_id=finding.rule_id,
                    severity=finding.severity.value,
                    confidence=finding.confidence.value,
                    title=finding.title,
                    file_path=file_path,
                    line_start=finding.line_start,
                    line_end=finding.line_end,
                    agent_name=finding.agent_name,
                    current_state=finding.current_state.value,
                    created_at=finding.created_at,
                )
                for finding, file_path in rows
            ]
