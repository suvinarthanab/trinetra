import enum
from datetime import datetime, timezone
from sqlalchemy import JSON, Enum, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from . import db

def utcnow():
    return datetime.now(timezone.utc)

class Role(str, enum.Enum):
    PARTICIPANT = "Participant"
    EVALUATOR = "Evaluator"
    ADMINISTRATOR = "Administrator"

class CaseStatus(str, enum.Enum):
    DRAFT = "Draft"
    PUBLISHED = "Published"
    ARCHIVED = "Archived"

class ProgressStatus(str, enum.Enum):
    ACTIVE = "Active"
    SUBMITTED = "Submitted"
    COMPLETED = "Completed"

class ReportStatus(str, enum.Enum):
    DRAFT = "Draft"
    SUBMITTED = "Submitted"
    LOCKED = "Locked"

class User(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    google_subject: Mapped[str | None] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(default="")
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None] = mapped_column(nullable=True)
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.PARTICIPANT)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_active_at: Mapped[datetime] = mapped_column(default=utcnow)

class Team(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    leader_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    max_members: Mapped[int] = mapped_column(default=4)

class TeamMember(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    __table_args__ = (UniqueConstraint("team_id", "user_id"),)

class Case(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    description: Mapped[str] = mapped_column(Text, default="")
    background: Mapped[str] = mapped_column(Text, default="")
    objectives: Mapped[str] = mapped_column(Text, default="")
    guidelines: Mapped[str] = mapped_column(Text, default="")
    difficulty: Mapped[str] = mapped_column(default="Medium")
    estimated_duration: Mapped[int] = mapped_column(default=60)
    status: Mapped[CaseStatus] = mapped_column(Enum(CaseStatus), default=CaseStatus.DRAFT)
    participant_role: Mapped[str] = mapped_column(default="")
    deliverables: Mapped[str] = mapped_column(Text, default="")

class Location(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case.id"))
    name: Mapped[str]
    model_asset: Mapped[str | None] = mapped_column(nullable=True)
    unlock_rule: Mapped[dict | None] = mapped_column(JSON, nullable=True)

class Hotspot(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("location.id"))
    name: Mapped[str]
    position: Mapped[dict] = mapped_column(JSON)
    type: Mapped[str]
    linked_item: Mapped[str | None] = mapped_column(nullable=True)
    prerequisite: Mapped[dict | None] = mapped_column(JSON, nullable=True)

class EvidenceItem(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case.id"))
    title: Mapped[str]
    type: Mapped[str]
    source: Mapped[str] = mapped_column(default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    prerequisite: Mapped[dict | None] = mapped_column(JSON, nullable=True)

class Device(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case.id"))
    name: Mapped[str]
    type: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)

class Artifact(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("device.id"))
    title: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSON)
    is_locked: Mapped[bool] = mapped_column(default=False)
    unlock_answer: Mapped[str | None] = mapped_column(nullable=True)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence_item.id"), nullable=True)

class Puzzle(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case.id"))
    title: Mapped[str]
    prompt: Mapped[str] = mapped_column(Text)
    type: Mapped[str]
    solution: Mapped[str] = mapped_column(Text)
    options: Mapped[list | None] = mapped_column(JSON, nullable=True)
    points: Mapped[int] = mapped_column(default=100)
    max_attempts: Mapped[int | None] = mapped_column(nullable=True)
    prerequisite: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    unlock_rule: Mapped[dict | None] = mapped_column(JSON, nullable=True)

class Hint(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    puzzle_id: Mapped[int] = mapped_column(ForeignKey("puzzle.id"))
    level: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    penalty: Mapped[int] = mapped_column(default=0)

class Suspect(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case.id"))
    name: Mapped[str]
    role: Mapped[str]
    profile: Mapped[str] = mapped_column(Text)
    stated_account: Mapped[str] = mapped_column(Text)

class CaseSolution(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case.id"), unique=True)
    culprit: Mapped[str] = mapped_column(Text)
    key_evidence: Mapped[list] = mapped_column(JSON)
    event_order: Mapped[list] = mapped_column(JSON)
    scoring: Mapped[dict] = mapped_column(JSON)

class CaseProgress(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id"), nullable=True)
    status: Mapped[ProgressStatus] = mapped_column(Enum(ProgressStatus), default=ProgressStatus.ACTIVE)
    score: Mapped[int] = mapped_column(default=0)
    ack_guidelines: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    __table_args__ = (UniqueConstraint("case_id", "user_id"),)

class CollectedEvidence(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    progress_id: Mapped[int] = mapped_column(ForeignKey("case_progress.id"))
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence_item.id"))
    collected_at: Mapped[datetime] = mapped_column(default=utcnow)
    collector_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    tags: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("progress_id", "evidence_id"),)

class PuzzleAttempt(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    progress_id: Mapped[int] = mapped_column(ForeignKey("case_progress.id"))
    puzzle_id: Mapped[int] = mapped_column(ForeignKey("puzzle.id"))
    answer: Mapped[str] = mapped_column(Text)
    result: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

class HintUsage(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    progress_id: Mapped[int] = mapped_column(ForeignKey("case_progress.id"))
    hint_id: Mapped[int] = mapped_column(ForeignKey("hint.id"))
    used_at: Mapped[datetime] = mapped_column(default=utcnow)

class TimelineEvent(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    progress_id: Mapped[int] = mapped_column(ForeignKey("case_progress.id"))
    event_time: Mapped[str]
    description: Mapped[str] = mapped_column(Text)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    last_editor_id: Mapped[int] = mapped_column(ForeignKey("user.id"))

class CorrelationLink(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    progress_id: Mapped[int] = mapped_column(ForeignKey("case_progress.id"))
    evidence_a_id: Mapped[int] = mapped_column(ForeignKey("evidence_item.id"))
    evidence_b_id: Mapped[int] = mapped_column(ForeignKey("evidence_item.id"))
    relation: Mapped[str]

class SuspectAssessment(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    progress_id: Mapped[int] = mapped_column(ForeignKey("case_progress.id"))
    suspect_id: Mapped[int] = mapped_column(ForeignKey("suspect.id"))
    relation: Mapped[str]
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[int] = mapped_column(default=50)

class Report(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    progress_id: Mapped[int] = mapped_column(ForeignKey("case_progress.id"), unique=True)
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[ReportStatus] = mapped_column(Enum(ReportStatus), default=ReportStatus.DRAFT)
    auto_score: Mapped[int] = mapped_column(default=0)
    manual_score: Mapped[int | None] = mapped_column(nullable=True)
    feedback: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[datetime | None] = mapped_column(nullable=True)

class Asset(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int | None] = mapped_column(ForeignKey("case.id"), nullable=True)
    path: Mapped[str]
    type: Mapped[str]
    size: Mapped[int]

class AuditLog(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)
    action: Mapped[str]
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
