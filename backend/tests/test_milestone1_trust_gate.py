from __future__ import annotations

import uuid


def test_milestone_1_agent_auth_independent_authorization_and_verifiable_audit(client):
    """Milestone 1 Gate:
    An agent authenticates, requests an action, is independently authorised (PERMIT)
    or rejected (DENY / REQUIRE_HUMAN_APPROVAL) against its delegated mandate and
    policy engine, and leaves a cryptographically verifiable audit trail.
    """
    # 1. Bootstrap Enterprise Identity
    org = client.post(
        "/api/v1/organisations",
        json={
            "name": "Milestone One Enterprise KE",
            "slug": "milestone-one-ke",
            "country_code": "KE",
            "base_currency": "KES",
            "supported_currencies": ["KES"],
            "admin_email": "admin@m1.co.ke",
            "admin_full_name": "M1 Admin",
            "admin_password": "StrongPass123!",
        },
    )
    assert org.status_code == 201
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "milestone-one-ke", "email": "admin@m1.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]

    # 2. Register Agent
    agent = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_code": "M1-AGENT-01",
            "name": "Milestone 1 Governed Agent",
            "classification": "payment_reconciliation",
            "autonomy_level": "L2",
            "capabilities": ["transactions:write"],
        },
    ).json()

    # 3. Issue Delegated Mandate
    mandate = client.post(
        "/api/v1/mandates",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_id": agent["id"],
            "permitted_categories": ["office_supplies"],
            "permitted_tx_types": ["invoice_payment"],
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
    ).json()

    # 4. Agent Authenticates
    agent_tok = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "milestone-one-ke",
            "agent_code": "M1-AGENT-01",
            "secret": agent["bootstrap_secret"],
            "attestation_hash": agent["attestation_hash"],
        },
    ).json()["access_token"]

    # 5a. In-scope, within-limit action -> independently AUTHORISED (PERMIT)
    r_permit = client.post(
        "/api/v1/policies/authorize-action",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "mandate_id": mandate["id"],
            "action_type": "invoice_payment",
            "category": "office_supplies",
            "amount": "25000.00",
            "currency": "KES",
            "rail": "local_sandbox",
            "country": "KE",
            "resource_id": f"ACT-{uuid.uuid4().hex[:6]}",
        },
    )
    assert r_permit.status_code == 200, r_permit.text
    assert r_permit.json()["outcome"] == "PERMIT"
    assert r_permit.json()["mandate_version"] == 1

    # 5b. Above step-up threshold -> REQUIRE_HUMAN_APPROVAL
    r_stepup = client.post(
        "/api/v1/policies/authorize-action",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "mandate_id": mandate["id"],
            "action_type": "invoice_payment",
            "category": "office_supplies",
            "amount": "75000.00",
            "currency": "KES",
            "rail": "local_sandbox",
            "country": "KE",
            "resource_id": f"ACT-{uuid.uuid4().hex[:6]}",
        },
    )
    assert r_stepup.status_code == 200
    assert r_stepup.json()["outcome"] == "REQUIRE_HUMAN_APPROVAL"

    # 5c. Out-of-scope category / over per-txn limit -> independently REJECTED (DENY)
    r_deny = client.post(
        "/api/v1/policies/authorize-action",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "mandate_id": mandate["id"],
            "action_type": "invoice_payment",
            "category": "construction",
            "amount": "250000.00",
            "currency": "KES",
            "rail": "local_sandbox",
            "country": "KE",
            "resource_id": f"ACT-{uuid.uuid4().hex[:6]}",
        },
    )
    assert r_deny.status_code == 200
    assert r_deny.json()["outcome"] == "DENY"
    assert "MANDATE_SCOPE_VIOLATION" in r_deny.json()["reason_codes"]
    assert "SPENDING_LIMIT_EXCEEDED" in r_deny.json()["reason_codes"]

    # 5d. Revoke mandate -> immediately REJECTED (DENY)
    client.post(
        f"/api/v1/mandates/{mandate['id']}/revoke",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Milestone 1 revocation check"},
    )
    r_rev = client.post(
        "/api/v1/policies/authorize-action",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "mandate_id": mandate["id"],
            "action_type": "invoice_payment",
            "category": "office_supplies",
            "amount": "10000.00",
            "currency": "KES",
            "rail": "local_sandbox",
            "country": "KE",
            "resource_id": f"ACT-{uuid.uuid4().hex[:6]}",
        },
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["outcome"] == "DENY"
    assert "MANDATE_INACTIVE_OR_REVOKED" in r_rev.json()["reason_codes"]

    # 6. Verify complete hash-chained + HMAC-sealed audit trail
    verify = client.get("/api/v1/audit/verify", headers={"Authorization": f"Bearer {admin_tok}"})
    assert verify.status_code == 200
    assert verify.json()["chain_valid"] is True
    assert verify.json()["events_checked"] >= 8

    events = client.get("/api/v1/audit?limit=50", headers={"Authorization": f"Bearer {admin_tok}"}).json()
    event_types = [e["event_type"] for e in events]
    assert "agent_action_authorized" in event_types
    assert "agent_action_rejected" in event_types
