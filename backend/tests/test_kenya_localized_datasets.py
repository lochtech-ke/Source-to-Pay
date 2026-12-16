from __future__ import annotations

import csv
import json
import uuid
from decimal import Decimal
from pathlib import Path

from backend.tests.test_sprint5_payments_e2e import _full_setup

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "kenya_datasets"


def test_hf_kenya_oga_procurement_plan_e2e(client):
    """Tests Kenyan Ksh parsing, unit handling, and full S2P settlement using real rows
    from Hugging Face dataset Olive254/OGA_KE_ProcurementPlans."""
    env = _full_setup(client)

    plan_path = FIXTURES_DIR / "hf_oga_ke_procurement_plan_2024_2025.csv"
    with plan_path.open(encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f))

    # Row 1: Biro Pens Blue | Ksh50.00 | Pcs | 1000 | Ksh50,000.00
    # Row 6: Envelops A4 Branded | Ksh30.00 | Pcs | 5000 | Ksh150,000.00
    sample_rows = [rows[1], rows[6], rows[8]]
    created_reqs = []
    for row in sample_rows:
        desc = row[3].replace("\n", " ").strip()
        unit = row[5].strip()
        qty = row[6].strip()
        est_ksh = row[7].strip()
        prompt = f"Procure {qty} {unit} of {desc} for {est_ksh}"
        resp = client.post(
            "/api/v1/procurement/requisitions",
            headers={"Authorization": f"Bearer {env['proc_tok']}"},
            json={
                "department_id": env["dept_id"],
                "requester_id": env["emp_id"],
                "raw_prompt": prompt,
                "delivery_country": "KE",
            },
        )
        assert resp.status_code == 201, f"Failed on {prompt}: {resp.text}"
        data = resp.json()
        assert data["currency"] == "KES"
        assert data["quantity"] == int(qty)
        assert data["category_name"] == "office_supplies"
        created_reqs.append((data, Decimal(est_ksh.replace("Ksh", "").replace(",", ""))))

    # Verify exact Ksh estimation parsed for Biro Pens (50,000.00) and Envelopes A4 (150,000.00)
    assert Decimal(created_reqs[0][0]["estimated_amount"]) == Decimal("50000.00")
    assert Decimal(created_reqs[1][0]["estimated_amount"]) == Decimal("150000.00")
    assert created_reqs[2][0]["unit"] == "reams"

    # Run complete S2P -> Sandbox Settlement -> Reconciliation on Row 1 (Biro Pens Blue, 1000 Pcs, Ksh50,000.00)
    biro_req = created_reqs[0][0]
    rfq = client.post(
        "/api/v1/procurement/rfqs",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={"requisition_id": biro_req["id"], "supplier_ids": [env["sup_id"]]},
    ).json()
    quots = client.post(
        f"/api/v1/procurement/rfqs/{rfq['id']}/quotations",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={"supplier_id": env["sup_id"], "unit_price": "45.00", "tax_amount": "7200.00", "lead_time_days": 2},
    ).json()
    ap = client.post(
        f"/api/v1/procurement/requisitions/{biro_req['id']}/request-approval",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
    ).json()
    client.post(
        f"/api/v1/approvals/{ap['id']}/decide",
        headers={"Authorization": f"Bearer {env['fin_tok']}"},
        json={"approved": True, "comment": "Approved OGA Biro Pens requisition"},
    )
    po = client.post(
        "/api/v1/purchase-orders",
        headers={"Authorization": f"Bearer {env['proc_tok']}"},
        json={"requisition_id": biro_req["id"], "quotation_id": quots[0]["id"]},
    ).json()
    client.post(
        "/api/v1/goods-receipts",
        headers={"Authorization": f"Bearer {env['admin_tok']}"},
        json={"purchase_order_id": po["id"], "quantity_received": 1000, "quality_accepted": True},
    )
    inv = client.post(
        "/api/v1/invoices",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "supplier_id": env["sup_id"],
            "purchase_order_id": po["id"],
            "beneficiary_id": env["ben_id"],
            "invoice_number": "INV-OGA-BIRO-01",
            "quantity_invoiced": 1000,
            "unit_price": "45.00",
            "subtotal_amount": "45000.00",
            "tax_amount": "7200.00",
            "total_amount": "52200.00",
            "currency": "KES",
        },
    ).json()
    assert inv["three_way_match_status"] == "matched"

    tx = client.post(
        "/api/v1/transactions",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={
            "invoice_id": inv["id"],
            "agent_id": env["pay_agent_id"],
            "mandate_id": env["mandate_id"],
            "rail_type": "local_sandbox",
            "idempotency_key": f"oga-{uuid.uuid4().hex}",
        },
    ).json()
    assert tx["state"] == "READY_FOR_EXECUTION"
    settled = client.post(
        f"/api/v1/transactions/{tx['id']}/execute",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
        json={"simulate_outcome": "settled"},
    ).json()
    assert settled["state"] == "SETTLED"
    rec = client.post(
        f"/api/v1/reconciliation/{tx['id']}",
        headers={"Authorization": f"Bearer {env['pay_tok']}"},
    ).json()
    assert rec["status"] == "matched"


def test_github_ke_ocds_and_kaggle_kenya_classification(client):
    """Tests Kenyan OCDS tender items (GitHub timmKal01/ke-tenders-audit) and
    World Bank Kenya procurement notices (Kaggle theworldbank/procurement-notices)."""
    env = _full_setup(client)

    # 1. GitHub Kenyan OCDS tender releases -> food_supplies
    ocds_lines = (FIXTURES_DIR / "github_ke_ocds_releases.jsonl").read_text(encoding="utf-8").splitlines()
    for line in ocds_lines[:3]:
        rel = json.loads(line)
        title = rel["tender"]["title"]
        buyer = rel["buyer"]["name"]
        resp = client.post(
            "/api/v1/procurement/requisitions",
            headers={"Authorization": f"Bearer {env['proc_tok']}"},
            json={
                "department_id": env["dept_id"],
                "requester_id": env["emp_id"],
                "raw_prompt": f"Procure 200 kgs of {title} for {buyer} for Ksh80,000.00",
                "delivery_country": "KE",
            },
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["category_name"] == "food_supplies"
        assert resp.json()["quantity"] == 200

    # 2. Kaggle World Bank Kenya notices -> construction, energy_equipment, machinery_fleet
    with (FIXTURES_DIR / "kaggle_worldbank_kenya_procurement.csv").open(encoding="utf-8", errors="replace") as f:
        kg_rows = list(csv.DictReader(f))

    expected_map = [
        (kg_rows[0]["Bid Description"], "construction"),       # Water works distribution system for Mtwapa Town
        (kg_rows[2]["Bid Description"], "energy_equipment"),   # Supply and Installation of PV Power
        (kg_rows[3]["Bid Description"], "machinery_fleet"),    # Supply 1No. Truck mounted crane...
    ]
    for desc, expected_cat in expected_map:
        resp = client.post(
            "/api/v1/procurement/requisitions",
            headers={"Authorization": f"Bearer {env['proc_tok']}"},
            json={
                "department_id": env["dept_id"],
                "requester_id": env["emp_id"],
                "raw_prompt": f"{desc} for KES 450000",
                "delivery_country": "KE",
            },
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["category_name"] == expected_cat


def test_hf_three_way_matching_benchmark_cases(client):
    """Drives Procura's InvoiceService against real benchmark cases from Hugging Face
    DevLCodes/three-way-matching-dataset (exact_match, wrong_po_or_vendor_mismatch,
    invoice_math_or_tax_error, short_shipment_overbilled)."""
    env = _full_setup(client)
    cases = [
        json.loads(l)
        for l in (FIXTURES_DIR / "hf_three_way_matching_sample.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    by_scenario = {c["scenario"]: c for c in cases}

    def _run_case(case: dict, short_receive: bool = False):
        gt = json.loads(case["ground_truth_json"])
        po_gt = gt["purchase_order"]
        inv_gt = gt["invoice"]
        line0 = po_gt["lines"][0]
        qty = int(line0["qty"])
        unit_price = Decimal(str(line0["unit_price"]))

        # Use single consolidated line matching PO total for clean header-level 3-way test
        req = client.post(
            "/api/v1/procurement/requisitions",
            headers={"Authorization": f"Bearer {env['proc_tok']}"},
            json={
                "department_id": env["dept_id"],
                "requester_id": env["emp_id"],
                "title": f"HF Benchmark {case['case_id']}",
                "description": line0["description"],
                "category_name": "office_supplies",
                "quantity": 1,
                "estimated_amount": str(po_gt["total"]),
                "currency": "KES",
                "delivery_country": "KE",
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
            json={
                "supplier_id": env["sup_id"],
                "unit_price": str(po_gt["subtotal"]),
                "tax_amount": str(po_gt["tax"]),
                "shipping_amount": str(po_gt.get("freight", 0)),
                "lead_time_days": 3,
            },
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

        # Simulate warehouse receipt (full or zero if short_receive)
        if not short_receive:
            client.post(
                "/api/v1/goods-receipts",
                headers={"Authorization": f"Bearer {env['admin_tok']}"},
                json={"purchase_order_id": po["id"], "quantity_received": 1, "quality_accepted": True},
            )

        raw_doc = {
            "invoice_number": f"{inv_gt['invoice_number']}-{uuid.uuid4().hex[:4]}",
            "po_number": po["po_number"] if case["scenario"] != "wrong_po_or_vendor_mismatch" else "PO-WRONG-9999",
            "quantity_invoiced": 1,
            "unit_price": str(inv_gt["subtotal"]),
            "subtotal_amount": str(inv_gt["subtotal"]),
            "tax_amount": str(inv_gt["tax"]),
            "total_amount": str(inv_gt["total"]),
            "currency": "KES",
        }
        return client.post(
            "/api/v1/invoices",
            headers={"Authorization": f"Bearer {env['pay_tok']}"},
            json={
                "supplier_id": env["sup_id"],
                "purchase_order_id": po["id"],
                "beneficiary_id": env["ben_id"],
                "invoice_number": raw_doc["invoice_number"],
                "quantity_invoiced": 1,
                "unit_price": raw_doc["unit_price"],
                "subtotal_amount": raw_doc["subtotal_amount"],
                "tax_amount": raw_doc["tax_amount"],
                "shipping_amount": str(inv_gt.get("freight", 0)),
                "total_amount": raw_doc["total_amount"],
                "currency": "KES",
                "raw_document": raw_doc,
            },
        ).json()

    # 1. exact_match -> matched
    res_ok = _run_case(by_scenario["exact_match"])
    assert res_ok["three_way_match_status"] == "matched"

    # 2. wrong_po_or_vendor_mismatch -> discrepancy
    res_po = _run_case(by_scenario["wrong_po_or_vendor_mismatch"])
    assert res_po["three_way_match_status"] == "discrepancy"
    assert any("wrong_po_reference" in d for d in res_po["match_details"]["discrepancies"])

    # 3. invoice_math_or_tax_error (CASE_0017: <2% variance yet subtotal+tax != total!) -> discrepancy
    math_case = next(c for c in cases if c["case_id"] == "CASE_0017")
    res_math = _run_case(math_case)
    assert res_math["three_way_match_status"] == "discrepancy"
    assert "total_math_or_tax_error" in res_math["match_details"]["discrepancies"]

    # 4. short_shipment_overbilled -> discrepancy
    res_short = _run_case(by_scenario["short_shipment_overbilled"], short_receive=True)
    assert res_short["three_way_match_status"] == "discrepancy"
    assert any("qty_invoiced" in d for d in res_short["match_details"]["discrepancies"])
