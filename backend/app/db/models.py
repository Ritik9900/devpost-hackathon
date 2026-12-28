"""Tables (AGENTS.md 9). Postgres is the source of truth.

Stored: promises, consents, call metadata and jobs. Never stored: audio, transcripts, or phone
numbers and reference numbers in plain text.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.types import UTCDateTime

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        datetime: UTCDateTime(),
        dict[str, Any]: JSON(),
    }


def _id() -> Mapped[str]:
    return mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_id)


def _fk(target: str, *, nullable: bool = False, ondelete: str = "CASCADE") -> Mapped[Any]:
    return mapped_column(
        Uuid(as_uuid=False), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = _id()
    phone_hash: Mapped[str] = mapped_column(String(64), unique=True)  # HMAC, not a plain hash
    phone_encrypted: Mapped[str] = mapped_column(Text)
    timezone: Mapped[str | None] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(16), default="en-US")
    memory_profile_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Consent(Base):
    """Append only: the latest row of a kind is the current answer."""

    __tablename__ = "consents"

    id: Mapped[str] = _id()
    user_id: Mapped[str] = _fk("users.id")
    kind: Mapped[str] = mapped_column(String(32))
    granted: Mapped[bool] = mapped_column(Boolean)
    script_version: Mapped[str] = mapped_column(String(32))
    call_sid: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class CallSession(Base):
    __tablename__ = "call_sessions"
    __table_args__ = (Index("ix_call_sessions_user_created", "user_id", "created_at"),)

    id: Mapped[str] = _id()
    user_id: Mapped[str] = _fk("users.id")
    call_sid: Mapped[str] = mapped_column(String(64), unique=True)
    relay_session_id: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(32))
    token_hash: Mapped[str] = mapped_column(String(64))
    announced_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
    end_reason: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class PromiseRow(Base):
    __tablename__ = "promises"

    id: Mapped[str] = _id()
    user_id: Mapped[str] = _fk("users.id")
    session_id: Mapped[str] = _fk("call_sessions.id")
    replaces_promise_id: Mapped[str | None] = _fk("promises.id", nullable=True, ondelete="SET NULL")
    company: Mapped[str | None] = mapped_column(String(120))
    party: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(16))
    what: Mapped[str] = mapped_column(Text)
    success_test: Mapped[str | None] = mapped_column(Text)
    expected_detail: Mapped[str | None] = mapped_column(Text)
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str | None] = mapped_column(String(3))
    due_text: Mapped[str | None] = mapped_column(String(120))
    due_at: Mapped[datetime | None]
    due_has_time: Mapped[bool] = mapped_column(Boolean, default=False)
    reference_encrypted: Mapped[str | None] = mapped_column(Text)
    rep_first_name: Mapped[str | None] = mapped_column(String(40))
    conditions: Mapped[str | None] = mapped_column(Text)
    certainty: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16), index=True)
    read_back_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class PromiseEvent(Base):
    """Append only: corrections, outcomes, and whether a fact was heard or reported later."""

    __tablename__ = "promise_events"

    id: Mapped[str] = _id()
    promise_id: Mapped[str] = _fk("promises.id")
    type: Mapped[str] = mapped_column(String(32))
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class FollowupJob(Base):
    __tablename__ = "followup_jobs"
    __table_args__ = (
        UniqueConstraint("promise_id", "attempt", "run_at", name="uq_followup_jobs_attempt"),
        Index("ix_followup_jobs_status_run_at", "status", "run_at"),
    )

    id: Mapped[str] = _id()
    promise_id: Mapped[str] = _fk("promises.id")
    kind: Mapped[str] = mapped_column(String(16))
    run_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(16))
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    call_sid: Mapped[str | None] = mapped_column(String(64), index=True)
    last_error: Mapped[str | None] = mapped_column(String(64))
    dialed_at: Mapped[datetime | None] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
