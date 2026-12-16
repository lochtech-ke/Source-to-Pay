from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.auth import ActorContext, require_permission
from backend.database.session import get_db
from backend.models.finance import RiskAssessment
from backend.schemas.finance import RiskAssessmentOut

router = APIRouter(prefix="/risk", tags=["risk"])


@router.get("/assessments", response_model=list[RiskAssessmentOut])
def list_risk_assessments(
    actor: ActorContext = Depends(require_permission("risk", "read")),
    db: Session = Depends(get_db),
) -> list[RiskAssessment]:
    return list(
        db.scalars(
            select(RiskAssessment)
            .where(RiskAssessment.organisation_id == actor.organisation_id)
            .order_by(RiskAssessment.evaluated_at.desc())
            .limit(100)
        )
    )
