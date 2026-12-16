from __future__ import annotations

import uuid

from backend.tests.test_sprint5_payments_e2e import _create_matched_invoice, _full_setup


def test_unmatched_invoice_blocked_until_exception_approved_and_step_up_approval(client):
    env = _full_setup(client)

    # Create PO + GRN via helper, then create a discrepant invoice directly
    req = client.post(
        "/api/v1/procurement/requisitions",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={
            "department_id": env["dept_id"],
            "requester_id": env["emp_id"],
            "raw_prompt": "Procure 100 boxes of paper for KES 348000",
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
        json={"supplier_id": env["sup_id"], "unit_price": "3000.00", "tax_amount": "48000.00", "lead_time_days": 3},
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

    # Over-billed invoice -> discrepancy
    bad_inv = client.post(
        "/api/v1/invoices",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "supplier_id": env["sup_id"],
            "purchase_order_id": po["id"],
            "beneficiary_id": env["ben_id"],
            "invoice_number": "INV-EX-001",
            "quantity_invoiced": 100,
            "unit_price": "3200.00",
            "subtotal_amount": "320000.00",
            "tax_amount": "51200.00",
            "total_amount": "371200.00",
            "currency": "KES",
        },
    ).json()
    assert bad_inv["three_way_match_status"] == "discrepancy"

    # Unmatched invoice CANNOT proceed to payment
    blocked_tx = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": bad_inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": f"ex-{uuid.uuid4().hex}",
        },
    )
    assert blocked_tx.status_code == 403
    assert blocked_tx.json()["error"]["code"] == "INVOICE_NOT_MATCHED"

    # Human approves invoice exception -> now transaction enters PENDING_APPROVAL (amount 371,200 > step_up 250,000)
    ex_ap = client.post(
        f"/api/v1/invoices/{bad_inv['id']}/approve-exception",
        headers={"Authorization": f"Bearer {env['fin_tok']}"},
        json={"comment": "Approved supplier surcharge"},
    )
    assert ex_ap.status_code == 200
    assert ex_ap.json()["three_way_match_status"] == "exception_approved"

    tx = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": bad_inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": f"stepup-{uuid.uuid4().hex}",
        },
    ).json()
    assert tx["state"] == "PENDING_APPROVAL"

    # Cannot execute while PENDING_APPROVAL
    unapproved_exec = client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "settled"},
    )
    assert unapproved_exec.status_code == 409

    # Distinct finance approver approves transaction -> READY_FOR_EXECUTION -> SETTLED
    tx_ap = client.post(
        f"/api/v1/transactions/{tx['id']}/approve",
        headers={"Authorization": f"Bearer {env['fin_tok']}"},
        json={"approved": True, "comment": "Step-up verified"},
    )
    assert tx_ap.status_code == 200
    assert tx_ap.json()["state"] == "READY_FOR_EXECUTION"

    settled = client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "settled"},
    )
    assert settled.status_code == 200
    assert settled.json()["state"] == "SETTLED"


def test_dispute_resolution_sod_and_openapi_contract_and_security_headers(client):
    env = _full_setup(client)
    inv = _create_matched_invoice(client, env, "INV-DSP-001")
    tx = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": f"dsp-{uuid.uuid4().hex}",
        },
    ).json()
    client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "settled"},
    )

    # Open dispute and resolve with SoD check (requester cannot arbitrate)
    disp = client.post(
        "/api/v1/disputes",
        headers={"Authorization": f"Bearer {env['admin_tok']}"},
        json={
            "transaction_id": tx["id"],
            "dispute_type": "not_as_described",
            "claimed_amount": "116000.00",
            "description": "Damaged paper cartons delivered",
        },
    )
    assert disp.status_code == 201
    disp_id = disp.json()["id"]

    emp_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "nairobi-ent", "email": "emp@nairobient.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]
    sod_fail = client.post(
        f"/api/v1/disputes/{disp_id}/resolve",
        headers={"Authorization": f"Bearer {emp_tok}"},
        json={"accept_proposal": True, "shares": {"supplier": 100}, "note": "Self-resolve attempt"},
    )
    assert sod_fail.status_code == 403
    assert sod_fail.json()["error"]["code"] == "SOD_VIOLATION"

    res_ok = client.post(
        f"/api/v1/disputes/{disp_id}/resolve",
        headers={"Authorization": f"Bearer {env['fin_tok']}"},
        json={"accept_proposal": True, "shares": {"supplier": 100}, "note": "Supplier credit note agreed"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["status"] == "resolved"

    # Security headers and OpenAPI contract check
    openapi = client.get("/api/v1/openapi.json")
    assert openapi.status_code == 200
    assert openapi.headers.get("X-Content-Type-Options") == "nosniff"
    assert openapi.headers.get("X-Frame-Options") == "DENY"
    paths = openapi.json()["paths"]
    for prefix in (
        "/api/v1/auth/login",
        "/api/v1/organisations",
        "/api/v1/departments",
        "/api/v1/users",
        "/api/v1/agents",
        "/api/v1/mandates",
        "/api/v1/consents",
        "/api/v1/policies",
        "/api/v1/procurement/requisitions",
        "/api/v1/procurement/rfqs",
        "/api/v1/suppliers",
        "/api/v1/purchase-orders",
        "/api/v1/goods-receipts",
        "/api/v1/invoices",
        "/api/v1/transactions",
        "/api/v1/payments",
        "/api/v1/reconciliation",
        "/api/v1/approvals",
        "/api/v1/audit",
        "/api/v1/risk/assessments",
    ):
        assert prefix in paths, f"Missing OpenAPI endpoint: {prefix}"
