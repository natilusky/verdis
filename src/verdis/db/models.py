"""SQLAlchemy 2.0 async ORM models for Verdis database.

All 13 tables for persisting findings, projects, sessions, memory,
and configuration. Uses mapped_column style with type annotations.
"""

from __future__ import annotations

import enum
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


def _uuid() -> str:
    return str(uuid4())


def _utcnow() -> datetime:
    return datetime.now(tz=UTC)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class Severity(enum.StrEnum):
    """Finding severity levels."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


class Confidence(enum.StrEnum):
    """Finding confidence levels."""

    VERIFIED = "Verified"
    LIKELY = "Likely"
    POSSIBLE = "Possible"
    UNCERTAIN = "Uncertain"


class FindingState(enum.StrEnum):
    """Finding lifecycle states."""

    NEW = "NEW"
    REVIEWED = "REVIEWED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    IN_PROGRESS = "IN_PROGRESS"
    FIXED = "FIXED"
    VERIFIED = "VERIFIED"
    CLOSED = "CLOSED"
    DISMISSED = "DISMISSED"
    FALSE_POSITIVE = "FALSE_POSITIVE"
    WONT_FIX = "WONT_FIX"


class SessionStatus(enum.StrEnum):
    """Analysis session statuses."""

    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------


class Base(DeclarativeBase):
    """Declarative base for all Verdis ORM models."""


# ---------------------------------------------------------------------------
# 1. Projects
# ---------------------------------------------------------------------------


class Project(Base):
    """A project (directory) being analyzed by Verdis."""

    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    path: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    language: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown")
    file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_lines: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow, onupdate=_utcnow)

    # Relationships — passive_deletes=True lets SQL CASCADE handle deletion
    # instead of loading all ORM objects into memory.
    files: Mapped[list[FileRecord]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sessions: Mapped[list[AnalysisSession]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    schedules: Mapped[list[Schedule]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    change_logs: Mapped[list[ChangeLog]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (Index("ix_projects_path", "path"),)


# ---------------------------------------------------------------------------
# 2. Files
# ---------------------------------------------------------------------------


class FileRecord(Base):
    """A file tracked within a project."""

    __tablename__ = "files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    language: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown")
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_analyzed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow, onupdate=_utcnow)

    # Relationships
    project: Mapped[Project] = relationship(back_populates="files")
    findings: Mapped[list[FindingRecord]] = relationship(
        back_populates="file",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        UniqueConstraint("project_id", "file_path", name="uq_files_project_path"),
        Index("ix_files_project_id", "project_id"),
    )


# ---------------------------------------------------------------------------
# 3. Findings
# ---------------------------------------------------------------------------


class FindingRecord(Base):
    """A single finding discovered during code analysis."""

    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    file_id: Mapped[str] = mapped_column(
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    rule_id: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[Severity] = mapped_column(Enum(Severity), nullable=False)
    confidence: Mapped[Confidence] = mapped_column(Enum(Confidence), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggestion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False, default="unknown")
    line_start: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    line_end: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    agents_found_by: Mapped[str] = mapped_column(Text, nullable=False, default="")
    consensus: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    current_state: Mapped[FindingState] = mapped_column(
        Enum(FindingState),
        nullable=False,
        default=FindingState.NEW,
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow, onupdate=_utcnow)

    # Relationships
    file: Mapped[FileRecord] = relationship(back_populates="findings")
    session: Mapped[AnalysisSession | None] = relationship(back_populates="findings")
    state_transitions: Mapped[list[FindingStateTransition]] = relationship(
        back_populates="finding",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    evidence_records: Mapped[list[FindingEvidence]] = relationship(
        back_populates="finding",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    change_logs: Mapped[list[ChangeLog]] = relationship(
        back_populates="finding",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("ix_findings_file_id", "file_id"),
        Index("ix_findings_session_id", "session_id"),
        Index("ix_findings_fingerprint", "fingerprint"),
        Index("ix_findings_severity", "severity"),
        Index("ix_findings_state", "current_state"),
    )


# ---------------------------------------------------------------------------
# 4. Finding State Transitions
# ---------------------------------------------------------------------------


class FindingStateTransition(Base):
    """Audit trail for finding state changes."""

    __tablename__ = "finding_state_transitions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    finding_id: Mapped[str] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
    )
    from_state: Mapped[FindingState] = mapped_column(Enum(FindingState), nullable=False)
    to_state: Mapped[FindingState] = mapped_column(Enum(FindingState), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    transitioned_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)

    # Relationships
    finding: Mapped[FindingRecord] = relationship(back_populates="state_transitions")

    __table_args__ = (Index("ix_state_transitions_finding_id", "finding_id"),)


# ---------------------------------------------------------------------------
# 5. Finding Evidence
# ---------------------------------------------------------------------------


class FindingEvidence(Base):
    """Code snippet evidence associated with a finding."""

    __tablename__ = "finding_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    finding_id: Mapped[str] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
    )
    code_snippet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    start_line: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    context_before: Mapped[str] = mapped_column(Text, nullable=False, default="")
    context_after: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)

    # Relationships
    finding: Mapped[FindingRecord] = relationship(back_populates="evidence_records")

    __table_args__ = (Index("ix_evidence_finding_id", "finding_id"),)


# ---------------------------------------------------------------------------
# 6. Finding Duplicates
# ---------------------------------------------------------------------------


class FindingDuplicate(Base):
    """Tracks pairs of related/duplicate findings across runs."""

    __tablename__ = "finding_duplicates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    primary_finding_id: Mapped[str] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
    )
    duplicate_finding_id: Mapped[str] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
    )
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    merged_at: Mapped[datetime | None] = mapped_column(nullable=True)

    __table_args__ = (
        UniqueConstraint("primary_finding_id", "duplicate_finding_id", name="uq_finding_dup_pair"),
    )


# ---------------------------------------------------------------------------
# 7. Analysis Sessions
# ---------------------------------------------------------------------------


class AnalysisSession(Base):
    """A single analysis run on a project."""

    __tablename__ = "analysis_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    status: Mapped[SessionStatus] = mapped_column(
        Enum(SessionStatus),
        nullable=False,
        default=SessionStatus.IN_PROGRESS,
    )
    findings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Relationships
    project: Mapped[Project] = relationship(back_populates="sessions")
    findings: Mapped[list[FindingRecord]] = relationship(back_populates="session")

    __table_args__ = (Index("ix_sessions_project_id", "project_id"),)


# ---------------------------------------------------------------------------
# 8. Episodic Memory
# ---------------------------------------------------------------------------


class EpisodicMemory(Base):
    """Session-specific learnings for an agent."""

    __tablename__ = "episodic_memory"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_episodic_agent_name", "agent_name"),
        Index("ix_episodic_session_id", "session_id"),
    )


# ---------------------------------------------------------------------------
# 9. Semantic Memory
# ---------------------------------------------------------------------------


class SemanticMemory(Base):
    """Persistent facts and patterns learned by an agent."""

    __tablename__ = "semantic_memory"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow, onupdate=_utcnow)

    __table_args__ = (
        UniqueConstraint("agent_name", "project_id", "key", name="uq_semantic_agent_project_key"),
    )


# ---------------------------------------------------------------------------
# 10. Procedural Memory
# ---------------------------------------------------------------------------


class ProceduralMemory(Base):
    """Learned workflows with success rate tracking."""

    __tablename__ = "procedural_memory"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    workflow_name: Mapped[str] = mapped_column(String(255), nullable=False)
    steps: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    success_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_used_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("agent_name", "workflow_name", name="uq_procedural_agent_workflow"),
        Index("ix_procedural_agent_name", "agent_name"),
    )


# ---------------------------------------------------------------------------
# 11. User Preferences
# ---------------------------------------------------------------------------


class UserPref(Base):
    """Key-value configuration preferences."""

    __tablename__ = "user_prefs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow, onupdate=_utcnow)


# ---------------------------------------------------------------------------
# 12. Schedules
# ---------------------------------------------------------------------------


class Schedule(Base):
    """Scheduled analysis for a project."""

    __tablename__ = "schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    cron_expression: Mapped[str] = mapped_column(String(100), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(nullable=False, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)

    # Relationships
    project: Mapped[Project] = relationship(back_populates="schedules")


# ---------------------------------------------------------------------------
# 13. Change Log
# ---------------------------------------------------------------------------


class ChangeLog(Base):
    """Audit trail for project and finding changes."""

    __tablename__ = "change_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    finding_id: Mapped[str | None] = mapped_column(
        ForeignKey("findings.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_utcnow)

    # Relationships
    project: Mapped[Project] = relationship(back_populates="change_logs")
    finding: Mapped[FindingRecord | None] = relationship(back_populates="change_logs")

    __table_args__ = (
        Index("ix_changelog_project_id", "project_id"),
        Index("ix_changelog_action", "action"),
    )
