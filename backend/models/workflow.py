from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.database.base import (
    Base,
    JSONType,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utcnow,
)


class WorkflowInstance(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "workflow_instances"

    workflow_type: Mapped[str] = mapped_column(String(80), nullable=False, default="s2p_end_to_end")
    business_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    current_step: Mapped[str] = mapped_column(String(64), nullable=False, default="REQUEST")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")  # running | waiting_human | completed | failed | cancelled
    state_payload: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class WorkflowStepLog(Base, UUIDPrimaryKeyMixin, TenantScopedMixin):
    __tablename__ = "workflow_step_logs"

    workflow_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workflow_instances.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # completed | waiting | failed
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    output_summary: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    recorded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
