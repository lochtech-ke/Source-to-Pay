from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.workflow import WorkflowInstance, WorkflowStepLog


class DurableWorkflowEngine:
    """PostgreSQL-persisted durable workflow tracker with step idempotency & recovery."""

    @staticmethod
    def start_or_get(
        db: Session,
        *,
        organisation_id: uuid.UUID,
        business_key: str,
        workflow_type: str = "s2p_end_to_end",
    ) -> WorkflowInstance:
        existing = db.scalar(
            select(WorkflowInstance).where(
                WorkflowInstance.organisation_id == organisation_id,
                WorkflowInstance.business_key == business_key,
                WorkflowInstance.workflow_type == workflow_type,
            )
        )
        if existing:
            return existing
        wf = WorkflowInstance(
            organisation_id=organisation_id,
            workflow_type=workflow_type,
            business_key=business_key,
            current_step="REQUEST",
            status="running",
            state_payload={},
        )
        db.add(wf)
        db.flush()
        return wf

    @staticmethod
    def record_step(
        db: Session,
        *,
        wf: WorkflowInstance,
        step_name: str,
        status: str,
        idempotency_key: str,
        output_summary: dict[str, Any] | None = None,
        error_detail: str | None = None,
    ) -> WorkflowStepLog:
        existing = db.scalar(
            select(WorkflowStepLog).where(
                WorkflowStepLog.workflow_id == wf.id,
                WorkflowStepLog.step_name == step_name,
                WorkflowStepLog.idempotency_key == idempotency_key,
            )
        )
        if existing:
            return existing
        log = WorkflowStepLog(
            organisation_id=wf.organisation_id,
            workflow_id=wf.id,
            step_name=step_name,
            status=status,
            attempt=1,
            idempotency_key=idempotency_key,
            output_summary=output_summary or {},
            error_detail=error_detail,
        )
        wf.current_step = step_name
        wf.version += 1
        if status == "waiting":
            wf.status = "waiting_human"
        elif status == "failed":
            wf.status = "failed"
        elif step_name == "RECONCILIATION" and status == "completed":
            wf.status = "completed"
        else:
            wf.status = "running"
        db.add(log)
        db.flush()
        return log
