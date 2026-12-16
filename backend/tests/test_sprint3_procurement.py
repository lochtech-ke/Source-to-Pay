from __future__ import annotations


def _bootstrap_procurement_env(client):
    org = client.post(
        "/api/v1/organisations",
        json={
            "name": "Savannah Logistics Kenya",
            "slug": "savannah-log",
            "country_code": "KE",
            "base_currency": "KES",
            "supported_currencies": ["KES", "USD"],
            "admin_email": "admin@savannahlog.co.ke",
            "admin_full_name": "Admin",
            "admin_password": "StrongPass123!",
        },
    ).json()
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "savannah-log", "email": "admin@savannahlog.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]

    dept = client.post(
        "/api/v1/departments",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "code": "OPS",
            "name": "Nairobi Operations",
            "cost_center": "CC-NBO-01",
            "budget_allocated": "2000000.00",
            "budget_currency": "KES",
        },
    ).json()

    req_u = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "email": "emp@savannahlog.co.ke",
            "full_name": "Kamau Employee",
            "password": "StrongPass123!",
            "department_id": dept["id"],
            "role_names": ["requester"],
        },
    ).json()
    fin_u = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "email": "fin@savannahlog.co.ke",
            "full_name": "Achieng Finance",
            "password": "StrongPass123!",
            "department_id": dept["id"],
            "role_names": ["finance_approver"],
        },
    ).json()
    proc_agent = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "agent_code": "PROC-01",
            "name": "Procurement Agent",
            "classification": "procurement",
            "autonomy_level": "L2",
            "capabilities": [
                "requisitions:read",
                "requisitions:write",
                "rfqs:read",
                "rfqs:write",
                "purchase_orders:read",
                "purchase_orders:write",
                "suppliers:read",
                "suppliers:write",
            ],
        },
    ).json()
    agent_tok = client.post(
        "/api/v1/auth/agent-token",
        json={
            "organisation_slug": "savannah-log",
            "agent_code": "PROC-01",
            "secret": proc_agent["bootstrap_secret"],
            "attestation_hash": proc_agent["attestation_hash"],
        },
    ).json()["access_token"]
    fin_tok = client.post(
        "/api/v1/auth/login",
        json={"organisation_slug": "savannah-log", "email": "fin@savannahlog.co.ke", "password": "StrongPass123!"},
    ).json()["access_token"]

    return org["id"], admin_tok, dept["id"], req_u["id"], fin_tok, agent_tok


def test_full_procurement_rfq_approval_po_grn_flow(client):
    _org, admin_tok, dept_id, req_uid, fin_tok, agent_tok = _bootstrap_procurement_env(client)

    # Onboard two verified Kenyan suppliers
    s1 = client.post(
        "/api/v1/suppliers",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "supplier_code": "SUP-NBO-01",
            "legal_name": "Nairobi Office Hub Ltd",
            "tax_pin": "P051234567A",
            "country_code": "KE",
            "categories": ["office_supplies"],
        },
    ).json()
    s2 = client.post(
        "/api/v1/suppliers",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "supplier_code": "SUP-MBS-02",
            "legal_name": "Mombasa Paper Works Ltd",
            "tax_pin": "P059876543B",
            "country_code": "KE",
            "categories": ["office_supplies"],
        },
    ).json()

    # Agent must NOT be allowed to add supplier beneficiary bank details
    agent_ben = client.post(
        f"/api/v1/suppliers/{s1['id']}/beneficiaries",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "rail_type": "local_sandbox",
            "account_label": "Rogue Account",
            "account_number": "9999999999",
            "bank_or_paybill_code": "KCBKE",
            "currency": "KES",
            "bank_country": "KE",
        },
    )
    assert agent_ben.status_code == 403

    # Human adds verified beneficiary
    ben = client.post(
        f"/api/v1/suppliers/{s1['id']}/beneficiaries?auto_verify=true",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "rail_type": "local_sandbox",
            "account_label": "KCB Corporate KES",
            "account_number": "1100223344",
            "bank_or_paybill_code": "KCBKE",
            "currency": "KES",
            "bank_country": "KE",
        },
    )
    assert ben.status_code == 201

    # Prohibited category (gift_cards) is denied by PolicyEngine at intake
    blocked_req = client.post(
        "/api/v1/procurement/requisitions",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "department_id": dept_id,
            "requester_id": req_uid,
            "raw_prompt": "Buy 10 gift cards for KES 50000",
        },
    )
    assert blocked_req.status_code == 403
    assert blocked_req.json()["error"]["code"] == "POLICY_DENIED"

    # Natural language requisition via ProcurementAgent
    req = client.post(
        "/api/v1/procurement/requisitions",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={
            "department_id": dept_id,
            "requester_id": req_uid,
            "raw_prompt": "Procure 100 boxes of A4 printing paper and toner for KES 120000",
        },
    )
    assert req.status_code == 201, req.text
    req_data = req.json()
    assert req_data["quantity"] == 100
    assert req_data["category_name"] == "office_supplies"

    # Issue RFQ & collect 2 quotations -> SourcingAgent recommends best TCO
    rfq = client.post(
        "/api/v1/procurement/rfqs",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={"requisition_id": req_data["id"], "supplier_ids": [s1["id"], s2["id"]]},
    ).json()

    client.post(
        f"/api/v1/procurement/rfqs/{rfq['id']}/quotations",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={"supplier_id": s2["id"], "unit_price": "1150.00", "tax_amount": "18400.00", "lead_time_days": 10},
    )
    quots = client.post(
        f"/api/v1/procurement/rfqs/{rfq['id']}/quotations",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={"supplier_id": s1["id"], "unit_price": "980.00", "tax_amount": "15680.00", "lead_time_days": 3},
    ).json()
    best_q = next(q for q in quots if q["is_recommended"])
    assert best_q["supplier_id"] == s1["id"]

    # PO cannot be issued without human approval
    no_ap = client.post(
        "/api/v1/purchase-orders",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={"requisition_id": req_data["id"], "quotation_id": best_q["id"]},
    )
    assert no_ap.status_code == 403
    assert no_ap.json()["error"]["code"] == "APPROVAL_REQUIRED"

    # Request approval & finance approver approves
    ap = client.post(
        f"/api/v1/procurement/requisitions/{req_data['id']}/request-approval",
        headers={"Authorization": f"Bearer {agent_tok}"},
    ).json()
    decided = client.post(
        f"/api/v1/approvals/{ap['id']}/decide",
        headers={"Authorization": f"Bearer {fin_tok}"},
        json={"approved": True, "comment": "Approved per budget"},
    )
    assert decided.status_code == 200

    # Issue PO and record Goods Receipt
    po = client.post(
        "/api/v1/purchase-orders",
        headers={"Authorization": f"Bearer {agent_tok}"},
        json={"requisition_id": req_data["id"], "quotation_id": best_q["id"]},
    )
    assert po.status_code == 201
    po_data = po.json()

    grn = client.post(
        "/api/v1/goods-receipts",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"purchase_order_id": po_data["id"], "quantity_received": 100, "quality_accepted": True},
    )
    assert grn.status_code == 201
    assert grn.json()["quantity_received"] == 100
