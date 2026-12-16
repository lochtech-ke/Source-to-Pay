from __future__ import annotations

import datetime as dt
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from backend.core.errors import ProcuraError
from backend.core.security import utcnow
from backend.policies.engine import PolicyEngine, PolicyEvaluationInput
from backend.services.authority_service import (
    ApprovalService,
    LimitAndExposureService,
    MandateService,
)


def _setup_tenant_agent_dept(client):
    r = client.post(
        "/api/v1/organisations",
        json={
            "name": "Kilimani Holdings Ltd",
            "slug": "kilimani",
            "country_code": "KE",
            "base_currency": "KES",
            "supported_currencies": ["KES", "USD"],
            "admin_email": "admin@kilimani.co.ke",
            "admin_full_name": "Admin User",
            "admin_password": "StrongPass123!",
        },
    )
    assert r.status_code == 201
    org_id = r.json()["id"]
    token = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "kilimani", "email": "admin@kilimani.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]

    dept = client.post(
        "/api/v1/departments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "code": "PROC",
            "name": "Procurement",
            "cost_center": "CC-PROC-01",
            "budget_allocated": "5000000.00",
            "budget_currency": "KES",
        },
    ).json()

    agent = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "agent_code": "PAY-KE-01",
            "name": "Payment Agent",
            "classification": "payment_reconciliation",
            "autonomy_level": "L2",
            "capabilities": ["transactions:write"],
        },
    ).json()

    agent_tok = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "kilimani",
            "agent_code": "PAY-KE-01",
            "secret": agent["bootstrap_secret"],
            "attestation_hash": agent["attestation_hash"],
        },
    ).json()["access_token"]

    return org_id, token, dept["id"], agent["id"], agent_tok


def test_mandate_lifecycle_expiry_revocation_and_agent_cannot_self_modify(client, db):
    org_id, admin_tok, _dept_id, agent_id, agent_tok = _setup_tenant_agent_dept(client)

    # Agent must NOT be able to create or revoke mandates
    self_mandate = client.post(
        "/api/v1/mandates",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "agent_id": agent_id,
            "permitted_categories": ["office_supplies"],
            "limits": {
                "currency": "KES",
                "max_per_transaction": "100000.00",
                "daily_limit": "200000.00",
                "monthly_limit": "500000.00",
                "aggregate_exposure_limit": "1000000.00",
                "step_up_threshold": "50000.00",
            },
        },
    )
    assert self_mandate.status_code == 403

    # Admin issues an active mandate
    m_resp = client.post(
        "/api/v1/mandates",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_id": agent_id,
            "permitted_categories": ["office_supplies"],
            "permitted_currencies": ["KES"],
            "permitted_rails": ["local_sandbox"],
            "permitted_countries": ["KE"],
            "limits": {
                "currency": "KES",
                "max_per_transaction": "100000.00",
                "daily_limit": "200000.00",
                "monthly_limit": "500000.00",
                "aggregate_exposure_limit": "1000000.00",
                "step_up_threshold": "50000.00",
            },
        },
    )
    assert m_resp.status_code == 201, m_resp.text
    mandate_id = uuid.UUID(m_resp.json()["id"])

    # Valid mandate passes verification
    verified = MandateService.verify_mandate(
        db,
        organisation_id=uuid.UUID(org_id),
        mandate_id=mandate_id,
        agent_id=uuid.UUID(agent_id),
        category="office_supplies",
        currency="KES",
        rail="local_sandbox",
        country="KE",
        amount=Decimal("45000.00"),
    )
    assert verified.status == "active"

    # Exceeding per-txn limit fails
    with pytest.raises(ProcuraError) as exc_lim:
        MandateService.verify_mandate(
            db,
            organisation_id=uuid.UUID(org_id),
            mandate_id=mandate_id,
            agent_id=uuid.UUID(agent_id),
            amount=Decimal("150000.00"),
        )
    assert exc_lim.value.code == "LIMIT_EXCEEDED"

    # Revoke mandate -> immediately unusable at execution boundary
    rev = client.post(
        f"/api/v1/mandates/{mandate_id}/revoke",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Compromise precaution"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"

    db.expire_all()
    with pytest.raises(ProcuraError) as exc_rev:
        MandateService.verify_mandate(
            db,
            organisation_id=uuid.UUID(org_id),
            mandate_id=mandate_id,
            agent_id=uuid.UUID(agent_id),
        )
    assert exc_rev.value.code == "MANDATE_REVOKED_OR_INACTIVE"

    # Expired mandate rejected
    now = utcnow()
    exp_m = client.post(
        "/api/v1/mandates",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_id": agent_id,
            "permitted_categories": ["office_supplies"],
            "valid_from": (now - dt.timedelta(days=10)).isoformat(),
            "valid_until": (now - dt.timedelta(days=1)).isoformat(),
            "limits": {
                "currency": "KES",
                "max_per_transaction": "100000.00",
                "daily_limit": "200000.00",
                "monthly_limit": "500000.00",
                "aggregate_exposure_limit": "1000000.00",
                "step_up_threshold": "50000.00",
            },
        },
    )
    assert exp_m.status_code == 201
    with pytest.raises(ProcuraError) as exc_exp:
        MandateService.verify_mandate(
            db,
            organisation_id=uuid.UUID(org_id),
            mandate_id=uuid.UUID(exp_m.json()["id"]),
            agent_id=uuid.UUID(agent_id),
        )
    assert exc_exp.value.code == "MANDATE_EXPIRED"


def test_concurrent_exposure_reservations_cannot_overrun(client, db_session_factory):
    org_id, admin_tok, dept_id, agent_id, _agent_tok = _setup_tenant_agent_dept(client)

    m_resp = client.post(
        "/api/v1/mandates",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_id": agent_id,
            "permitted_categories": ["office_supplies"],
            "limits": {
                "currency": "KES",
                "max_per_transaction": "60000.00",
                "daily_limit": "100000.00",
                "monthly_limit": "500000.00",
                "aggregate_exposure_limit": "100000.00",
                "step_up_threshold": "50000.00",
            },
        },
    )
    assert m_resp.status_code == 201
    mandate_id = uuid.UUID(m_resp.json()["id"])

    def _attempt_reserve():
        with db_session_factory() as s:
            try:
                LimitAndExposureService.reserve_exposure(
                    s,
                    organisation_id=uuid.UUID(org_id),
                    mandate_id=mandate_id,
                    department_id=uuid.UUID(dept_id),
                    amount=Decimal("60000.00"),
                    currency="KES",
                )
                return "OK"
            except ProcuraError as exc:
                return exc.code

    # Two concurrent 60k reservations against a 100k aggregate cap -> exactly 1 succeeds, 1 fails
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: _attempt_reserve(), range(2)))

    assert outcomes.count("OK") == 1
    assert outcomes.count("LIMIT_EXCEEDED") + outcomes.count("EXPOSURE_LIMIT_EXCEEDED") == 1


def test_sod_approval_and_policy_outage_fail_closed(client, db):
    org_id, admin_tok, dept_id, agent_id, _agent_tok = _setup_tenant_agent_dept(client)

    # Create a requester and a finance_approver
    req_u = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "email": "emp@kilimani.co.ke",
            "full_name": "Employee Requester",
            "password": "StrongPass123!",
            "department_id": dept_id,
            "role_names": ["requester"],
        },
    ).json()
    fin_u = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "email": "cfo@kilimani.co.ke",
            "full_name": "Finance Approver",
            "password": "StrongPass123!",
            "department_id": dept_id,
            "role_names": ["finance_approver"],
        },
    ).json()

    req_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "kilimani", "email": "emp@kilimani.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]
    fin_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "kilimani", "email": "cfo@kilimani.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]

    approval = ApprovalService.request_approval(
        db,
        organisation_id=uuid.UUID(org_id),
        subject_type="requisition",
        subject_id=uuid.uuid4(),
        required_role="finance_approver",
        requester_user_id=uuid.UUID(req_u["id"]),
        requested_by_actor=req_u["id"],
    )

    # Requester cannot approve own request
    self_approve = client.post(
        f"/api/v1/approvals/{approval.id}/decide",
        headers={"Authorization": f"Bearer {req_tok}"},
        json={"approved": True},
    )
    assert self_approve.status_code == 403
    assert self_approve.json()["error"]["code"] == "SOD_VIOLATION"

    # Finance approver can approve
    ok_approve = client.post(
        f"/api/v1/approvals/{approval.id}/decide",
        headers={"Authorization": f"Bearer {fin_tok}"},
        json={"approved": True, "comment": "Budget verified"},
    )
    assert ok_approve.status_code == 200
    assert ok_approve.json()["decision"] == "approved"
    assert ok_approve.json()["approver_user_id"] == fin_u["id"]

    # Policy Engine outage (OPA unreachable) MUST fail closed with DENY
    outage_decision = PolicyEngine.evaluate(
        db,
        PolicyEvaluationInput(
            organisation_id=uuid.UUID(org_id),
            tenant_status="active",
            agent_id=uuid.UUID(agent_id),
            category="office_supplies",
            amount=Decimal("25000.00"),
        ),
        mode_override="opa",
        opa_url_override="http://127.0.0.1:59999/v1/data/procura/authz",
    )
    assert outage_decision.outcome == "DENY"
    assert "POLICY_ENGINE_UNAVAILABLE" in outage_decision.reason_codes
