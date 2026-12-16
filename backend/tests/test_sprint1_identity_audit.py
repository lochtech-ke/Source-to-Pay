from __future__ import annotations

from sqlalchemy import select

from backend.audit.service import AuditService
from backend.models.audit import AuditEvent


def _bootstrap_org_and_login(client, slug: str, email: str, password: str = "StrongPass123!") -> tuple[str, str]:
    r = client.post(
        "/api/v1/organisations",
        json={
            "name": f"Org {slug}",
            "slug": slug,
            "country_code": "KE",
            "base_currency": "KES",
            "supported_currencies": ["KES", "USD"],
            "admin_email": email,
            "admin_full_name": "Enterprise Admin",
            "admin_password": password,
        },
    )
    assert r.status_code == 201, r.text
    org_id = r.json()["id"]

    login = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": slug, "email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return org_id, login.json()["access_token"]


def test_tenant_isolation_and_rbac(client):
    org_a, token_a = _bootstrap_org_and_login(client, "savannah-ke", "admin@savannah.co.ke")
    org_b, token_b = _bootstrap_org_and_login(client, "rift-ke", "admin@rift.co.ke")

    # Cross-tenant access via header or org endpoint must fail
    r_cross = client.get(f"/api/v1/organisations/{org_b}", headers={"Authorization": f"Bearer {token_a}"})
    assert r_cross.status_code == 403
    assert r_cross.json()["error"]["code"] == "TENANT_ISOLATION_VIOLATION"

    r_header = client.get(
        "/api/v1/departments",
        headers={"Authorization": f"Bearer {token_a}", "X-Tenant-ID": org_b},
    )
    assert r_header.status_code == 403

    # Create department + requester user in org A; requester cannot register agents
    dept = client.post(
        "/api/v1/departments",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "code": "FIN",
            "name": "Finance",
            "cost_center": "CC-FIN-01",
            "budget_allocated": "2500000.00",
            "budget_currency": "KES",
        },
    )
    assert dept.status_code == 201
    dept_id = dept.json()["id"]

    req_user = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "email": "requester@savannah.co.ke",
            "full_name": "Wanjiku Requester",
            "password": "UserPass123!",
            "department_id": dept_id,
            "role_names": ["requester"],
        },
    )
    assert req_user.status_code == 201

    req_login = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "savannah-ke", "email": "requester@savannah.co.ke", "password": "UserPass123!"},
    )
    req_token = req_login.json()["access_token"]

    forbidden_agent = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {req_token}"},
        json={
            "agent_code": "PROC-01",
            "name": "Procurement Agent",
            "classification": "procurement",
            "autonomy_level": "L1",
            "capabilities": ["requisitions:write"],
        },
    )
    assert forbidden_agent.status_code == 403
    assert forbidden_agent.json()["error"]["code"] == "FORBIDDEN"


def test_agent_authentication_key_rotation_and_suspension(client):
    _org_id, admin_token = _bootstrap_org_and_login(client, "nairobi-corp", "admin@nairobi.co.ke")

    reg = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "agent_code": "PROC-KE-01",
            "name": "Kenya Procurement Agent",
            "classification": "procurement",
            "autonomy_level": "L2",
            "capabilities": ["requisitions:read", "requisitions:write", "agents:read"],
        },
    )
    assert reg.status_code == 201, reg.text
    agent_data = reg.json()
    agent_id = agent_data["id"]

    # Unauthenticated agent rejected
    bad_tok = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "nairobi-corp",
            "agent_code": "PROC-KE-01",
            "secret": "wrong-secret",
            "attestation_hash": agent_data["attestation_hash"],
        },
    )
    assert bad_tok.status_code == 401

    # Attestation mismatch rejected
    bad_att = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "nairobi-corp",
            "agent_code": "PROC-KE-01",
            "secret": agent_data["bootstrap_secret"],
            "attestation_hash": "tampered_hash",
        },
    )
    assert bad_att.status_code == 403

    # Valid agent gets short-lived token
    tok_resp = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "nairobi-corp",
            "agent_code": "PROC-KE-01",
            "secret": agent_data["bootstrap_secret"],
            "attestation_hash": agent_data["attestation_hash"],
        },
    )
    assert tok_resp.status_code == 200
    agent_jwt = tok_resp.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {agent_jwt}"})
    assert me.status_code == 200
    assert me.json()["actor_type"] == "agent"

    # Agents cannot rotate their own keys or register agents (human-only)
    self_rot = client.post(
        f"/api/v1/agents/{agent_id}/rotate-key",
        headers={"Authorization": f"Bearer {agent_jwt}"},
    )
    assert self_rot.status_code == 403

    # Admin rotates key -> previous agent JWT becomes invalid immediately
    rot = client.post(
        f"/api/v1/agents/{agent_id}/rotate-key",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert rot.status_code == 200
    assert rot.json()["key_id"] == 2

    stale_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {agent_jwt}"})
    assert stale_me.status_code == 401

    # New secret works, then suspend -> rejected
    tok_resp2 = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "nairobi-corp",
            "agent_code": "PROC-KE-01",
            "secret": rot.json()["bootstrap_secret"],
            "attestation_hash": agent_data["attestation_hash"],
        },
    )
    assert tok_resp2.status_code == 200
    agent_jwt2 = tok_resp2.json()["access_token"]

    susp = client.post(
        f"/api/v1/agents/{agent_id}/status",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"status": "suspended", "reason": "Routine security review"},
    )
    assert susp.status_code == 200

    blocked_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {agent_jwt2}"})
    assert blocked_me.status_code == 403


def test_audit_chain_verification_and_tamper_detection(client, db_session_factory):
    org_id, admin_token = _bootstrap_org_and_login(client, "audit-ke", "admin@audit.co.ke")
    client.post(
        "/api/v1/departments",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "code": "OPS",
            "name": "Operations",
            "cost_center": "CC-OPS-01",
            "budget_allocated": "500000.00",
            "budget_currency": "KES",
        },
    )

    verify_ok = client.get("/api/v1/audit/verify", headers={"Authorization": f"Bearer {admin_token}"})
    assert verify_ok.status_code == 200
    assert verify_ok.json()["chain_valid"] is True
    assert verify_ok.json()["events_checked"] == 2

    # Simulate direct DB tampering on an audit payload -> must fail verification
    with db_session_factory() as s:
        ev = s.scalar(select(AuditEvent).order_by(AuditEvent.seq_number.desc()).limit(1))
        assert ev is not None
        ev.payload = {"cost_center": "CC-TAMPERED", "budget_allocated": "999999999"}
        s.commit()

    verify_bad = client.get("/api/v1/audit/verify", headers={"Authorization": f"Bearer {admin_token}"})
    assert verify_bad.status_code == 200
    assert verify_bad.json()["chain_valid"] is False
    assert "mismatch" in verify_bad.json()["error"]


def test_client_user_profile_update_password_change_and_agent_guard(client):
    _org_id, admin_token = _bootstrap_org_and_login(client, "profile-ke", "admin@profile.co.ke")

    dept = client.post(
        "/api/v1/departments",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "code": "PROC",
            "name": "Procurement",
            "cost_center": "CC-PROC-01",
            "budget_allocated": "1500000.00",
            "budget_currency": "KES",
        },
    ).json()
    client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": "buyer@profile.co.ke",
            "full_name": "Njeri Buyer",
            "password": "OldPassword123!",
            "department_id": dept["id"],
            "role_names": ["requester"],
        },
    )
    user_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "profile-ke", "email": "buyer@profile.co.ke", "password": "OldPassword123!"},
    ).json()["access_token"]

    # Read profile
    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {user_tok}"})
    assert me.status_code == 200, me.text
    assert me.json()["organisation_slug"] == "profile-ke"
    assert me.json()["cost_center"] == "CC-PROC-01"
    assert "requester" in me.json()["roles"]

    # Update profile fields
    upd = client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={
            "full_name": "Njeri Wambui",
            "job_title": "Senior Procurement Officer",
            "phone": "+254712345678",
            "preferred_currency": "USD",
            "preferred_language": "sw",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Njeri Wambui"
    assert upd.json()["job_title"] == "Senior Procurement Officer"
    assert upd.json()["preferred_currency"] == "USD"
    assert upd.json()["preferred_language"] == "sw"

    # Unsupported currency rejected
    bad_cur = client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={"preferred_currency": "EUR"},
    )
    assert bad_cur.status_code == 400
    assert bad_cur.json()["error"]["code"] == "UNSUPPORTED_CURRENCY"

    # Change password and verify new login works
    pw = client.post(
        "/api/v1/users/me/password",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={"current_password": "OldPassword123!", "new_password": "NewPassword456!"},
    )
    assert pw.status_code == 200
    new_login = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "profile-ke", "email": "buyer@profile.co.ke", "password": "NewPassword456!"},
    )
    assert new_login.status_code == 200

    # Agent cannot access human client profile endpoint
    agent = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "agent_code": "PROC-P1",
            "name": "Proc Agent",
            "classification": "procurement",
            "autonomy_level": "L1",
            "capabilities": ["requisitions:read"],
        },
    ).json()
    agent_tok = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "profile-ke",
            "agent_code": "PROC-P1",
            "secret": agent["bootstrap_secret"],
            "attestation_hash": agent["attestation_hash"],
        },
    ).json()["access_token"]
    agent_me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {agent_tok}"})
    assert agent_me.status_code == 403
    assert agent_me.json()["error"]["code"] == "HUMAN_REQUIRED"
