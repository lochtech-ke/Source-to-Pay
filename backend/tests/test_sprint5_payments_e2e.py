from __future__ import annotations

import uuid

from backend.payments.state_machine import TransactionState, transition_state
from backend.core.errors import ProcuraError
import pytest


def _full_setup(client):
    org = client.post(
        "/api/v1/organisations",
        json={
            "name": "Nairobi Enterprise Holdings",
            "slug": "nairobi-ent",
            "country_code": "KE",
            "base_currency": "KES",
            "supported_currencies": ["KES", "USD"],
            "admin_email": "admin@nairobient.co.ke",
            "admin_full_name": "Enterprise Admin",
            "admin_password": "StrongPass123!",
        },
    ).json()
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "nairobi-ent", "email": "admin@nairobient.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]

    dept = client.post(
        "/api/v1/departments",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "code": "FIN",
            "name": "Corporate Services",
            "cost_center": "CC-CORP-01",
            "budget_allocated": "5000000.00",
            "budget_currency": "KES",
        },
    ).json()

    emp = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "email": "emp@nairobient.co.ke",
            "full_name": "Wanjiku Employee",
            "password": "StrongPass123!",
            "department_id": dept["id"],
            "role_names": ["requester"],
        },
    ).json()
    fin = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "email": "cfo@nairobient.co.ke",
            "full_name": "Omondi Finance",
            "password": "StrongPass123!",
            "department_id": dept["id"],
            "role_names": ["finance_approver"],
        },
    ).json()
    fin_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "nairobi-ent", "email": "cfo@nairobient.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]

    # Register Procurement Agent & Payment Agent
    proc_agent = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_code": "PROC-01",
            "name": "Procurement Agent",
            "classification": "procurement",
            "autonomy_level": "L2",
            "capabilities": [
                "requisitions:read", "requisitions:write", "rfqs:read", "rfqs:write",
                "purchase_orders:read", "purchase_orders:write", "suppliers:read",
            ],
        },
    ).json()
    proc_tok = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "nairobi-ent",
            "agent_code": "PROC-01",
            "secret": proc_agent["bootstrap_secret"],
            "attestation_hash": proc_agent["attestation_hash"],
        },
    ).json()["access_token"]

    pay_agent = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_code": "PAY-01",
            "name": "Payment & Reconciliation Agent",
            "classification": "payment_reconciliation",
            "autonomy_level": "L2",
            "capabilities": [
                "transactions:read", "transactions:write", "payments:read",
                "reconciliation:read", "reconciliation:write", "invoices:read", "invoices:write",
            ],
        },
    ).json()
    pay_tok = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "nairobi-ent",
            "agent_code": "PAY-01",
            "secret": pay_agent["bootstrap_secret"],
            "attestation_hash": pay_agent["attestation_hash"],
        },
    ).json()["access_token"]

    # Consent & Mandate
    client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"purpose": "initiate_payments", "terms_version": "1.0"},
    )
    mandate = client.post(
        "/api/v1/mandates",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_id": pay_agent["id"],
            "permitted_categories": ["office_supplies", "it_equipment"],
            "permitted_currencies": ["KES"],
            "permitted_rails": ["local_sandbox"],
            "permitted_countries": ["KE"],
            "limits": {
                "currency": "KES",
                "max_per_transaction": "500000.00",
                "daily_limit": "1000000.00",
                "monthly_limit": "3000000.00",
                "aggregate_exposure_limit": "5000000.00",
                "step_up_threshold": "250000.00",
            },
        },
    ).json()

    sup = client.post(
        "/api/v1/suppliers",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "supplier_code": "SUP-KE-001",
            "legal_name": "Nairobi Office Depot Ltd",
            "tax_pin": "P051998877Z",
            "country_code": "KE",
            "categories": ["office_supplies"],
        },
    ).json()
    ben = client.post(
        f"/api/v1/suppliers/{sup['id']}/beneficiaries?auto_verify=true",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "rail_type": "local_sandbox",
            "account_label": "KCB Main KES",
            "account_number": "1122334455",
            "bank_or_paybill_code": "KCBKE",
            "currency": "KES",
            "bank_country": "KE",
        },
    ).json()

    return {
        "org_id": org["id"],
        "admin_tok": admin_tok,
        "fin_tok": fin_tok,
        "proc_tok": proc_tok,
        "pay_tok": pay_tok,
        "dept_id": dept["id"],
        "emp_id": emp["id"],
        "pay_agent_id": pay_agent["id"],
        "mandate_id": mandate["id"],
        "sup_id": sup["id"],
        "ben_id": ben["id"],
    }


def _create_matched_invoice(client, env, inv_number: str, amount_total: str = "116000.00", unit_price: str = "1000.00", tax: str = "16000.00"):
    req = client.post(
        "/api/v1/procurement/requisitions",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={
            "department_id": env["dept_id"],
            "requester_id": env["emp_id"],
            "raw_prompt": f"Procure 100 boxes of office paper for KES {amount_total}",
        },
    ).json()
    rfq = client.post(
        "/api/v1/procurement/rfqs",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={"requisition_id": req["id"], "supplier_ids": [env["sup_id"]]},
    ).json()
    quots = client.post(
        f"/api/v1/procurement/rfqs/{rfq['id']}/quotations",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={"supplier_id": env["sup_id"], "unit_price": unit_price, "tax_amount": tax, "lead_time_days": 3},
    ).json()
    ap = client.post(
        f"/api/v1/procurement/requisitions/{req['id']}/request-approval",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
    ).json()
    client.post(
        f"/api/v1/approvals/{ap['id']}/decide",
        headers={"Authorization": f"Bearer {env['fin_tok']}"},
        json={"approved": True},
    )
    po = client.post(
        "/api/v1/purchase-orders",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={"requisition_id": req["id"], "quotation_id": quots[0]["id"]},
    ).json()
    client.post(
        "/api/v1/goods-receipts",
        headers={"Authorization": f"Bearer {env['admin_tok']}"},
        json={"purchase_order_id": po["id"], "quantity_received": 100, "quality_accepted": True},
    )
    inv = client.post(
        "/api/v1/invoices",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "supplier_id": env["sup_id"],
            "purchase_order_id": po["id"],
            "beneficiary_id": env["ben_id"],
            "invoice_number": inv_number,
            "quantity_invoiced": 100,
            "unit_price": unit_price,
            "subtotal_amount": str(float(unit_price) * 100),
            "tax_amount": tax,
            "total_amount": amount_total,
            "currency": "KES",
        },
    ).json()
    return inv


def test_complete_end_to_end_s2p_payment_and_reconciliation(client):
    env = _full_setup(client)
    inv = _create_matched_invoice(client, env, "INV-E2E-001")

    idem = f"idem-{uuid.uuid4().hex}"
    tx_resp = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": idem,
        },
    )
    assert tx_resp.status_code == 201, tx_resp.text
    tx = tx_resp.json()
    assert tx["state"] == "READY_FOR_EXECUTION"

    # Duplicate transaction creation with same idempotency key returns identical record
    tx_dup = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": idem,
        },
    )
    assert tx_dup.json()["id"] == tx["id"]

    # Execute through LocalSandboxPaymentAdapter
    exec_resp = client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "settled"},
    )
    assert exec_resp.status_code == 200
    assert exec_resp.json()["state"] == "SETTLED"
    assert exec_resp.json()["provider_reference"].startswith("SBX-")

    # Reconcile
    rec = client.post(
        f"/api/v1/reconciliation/{tx['id']}",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
    )
    assert rec.status_code == 200
    assert rec.json()["status"] == "matched"
    assert len(rec.json()["journal_entries"]) == 4

    # Verify timeline, analytics overview, and audit chain integrity
    tl = client.get(f"/api/v1/transactions/{tx['id']}/timeline", headers={"Authorization": f"Bearer {env['pay_tok']}"})
    assert tl.status_code == 200
    assert tl.json()["attempts"][0]["is_sandbox"] is True
    assert len(tl.json()["audit_events"]) >= 3

    overview = client.get("/api/v1/analytics/overview", headers={"Authorization": f"Bearer {env['admin_tok']}"})
    assert overview.status_code == 200
    assert overview.json()["settled_payments"] == 1
    assert overview.json()["total_procurement_spend"] == "116000.00"

    verify = client.get("/api/v1/audit/verify", headers={"Authorization": f"Bearer {env['admin_tok']}"})
    assert verify.json()["chain_valid"] is True


def test_timeout_prevents_blind_retry_and_recovers_via_inquiry(client):
    env = _full_setup(client)
    inv = _create_matched_invoice(client, env, "INV-TMO-001")

    tx = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": f"tmo-{uuid.uuid4().hex}",
        },
    ).json()

    # Simulate timeout -> enters UNDER_INVESTIGATION
    tmo = client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "timeout"},
    )
    assert tmo.status_code == 200
    assert tmo.json()["state"] == "UNDER_INVESTIGATION"

    # Blind retry is blocked
    blind_retry = client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "settled"},
    )
    assert blind_retry.status_code == 409
    assert blind_retry.json()["error"]["code"] == "TRANSACTION_UNDER_INVESTIGATION"

    # Safe inquiry recovers settlement without creating a second payment attempt
    recov = client.post(
        f"/api/v1/transactions/{tx['id']}/inquire",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
    )
    assert recov.status_code == 200
    assert recov.json()["state"] == "SETTLED"


def test_revoked_mandate_blocked_at_execution_and_state_machine_guards(client):
    env = _full_setup(client)
    inv = _create_matched_invoice(client, env, "INV-REV-001")

    tx = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": f"rev-{uuid.uuid4().hex}",
        },
    ).json()
    assert tx["state"] == "READY_FOR_EXECUTION"

    # Revoke mandate AFTER transaction was authorised/prepared
    client.post(
        f"/api/v1/mandates/{env['mandate_id']}/revoke",
        headers={"Authorization": f"Bearer {env['admin_tok']}"},
        json={"reason": "Emergency authority freeze"},
    )

    # Execution boundary MUST reject revoked mandate
    exec_blocked = client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "settled"},
    )
    assert exec_blocked.status_code == 403
    assert exec_blocked.json()["error"]["code"] == "MANDATE_REVOKED_OR_INACTIVE"

    # Invalid state machine transition rejected
    with pytest.raises(ProcuraError):
        transition_state("CREATED", TransactionState.SETTLED)
