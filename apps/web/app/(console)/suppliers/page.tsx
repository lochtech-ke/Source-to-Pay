"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Supplier } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

export default function SuppliersPage() {
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [code, setCode] = useState("");
  const [legalName, setLegalName] = useState("");
  const [taxPin, setTaxPin] = useState("");
  const [benSupplierId, setBenSupplierId] = useState("");
  const [acctLabel, setAcctLabel] = useState("");
  const [acctNum, setAcctNum] = useState("");
  const [bankCode, setBankCode] = useState("KCBKE");
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    const data = await apiFetch<Supplier[]>("/suppliers");
    setSuppliers(data);
    if (!benSupplierId && data.length > 0) setBenSupplierId(data[0].id);
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  async function onboardSupplier(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/suppliers", {
        method: "POST",
        body: JSON.stringify({
          supplier_code: code,
          legal_name: legalName,
          tax_pin: taxPin || null,
          country_code: "KE",
          categories: ["office_supplies"],
          kyb_status: "verified",
          sanctions_status: "clear",
        }),
      });
      setCode("");
      setLegalName("");
      setTaxPin("");
      setMsg("Supplier onboarded.");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to onboard supplier");
    }
  }

  async function addBeneficiary(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch(`/suppliers/${benSupplierId}/beneficiaries`, {
        method: "POST",
        body: JSON.stringify({
          rail_type: "local_sandbox",
          account_label: acctLabel,
          account_number: acctNum,
          bank_or_paybill_code: bankCode,
          currency: "KES",
          bank_country: "KE",
        }),
      });
      setAcctLabel("");
      setAcctNum("");
      setMsg("Beneficiary added (pending human verification).");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to add beneficiary");
    }
  }

  async function verifyBeneficiary(benId: string) {
    setMsg(null);
    try {
      await apiFetch(`/suppliers/beneficiaries/${benId}/verify?verified=true`, { method: "POST" });
      setMsg("Beneficiary verified.");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Verification failed");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Suppliers &amp; Verified Beneficiaries</h1>
        <p className="text-xs text-slate-500">KYB status, sanctions screening, and human-verified payout accounts.</p>
      </div>
      {msg && <div className="rounded bg-sky-50 border border-sky-200 px-3 py-2 text-xs text-sky-800">{msg}</div>}

      <div className="grid gap-4 md:grid-cols-2">
        <form onSubmit={onboardSupplier} className="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5 text-xs">
          <h2 className="text-sm font-semibold">Onboard Supplier</h2>
          <div className="grid grid-cols-2 gap-2">
            <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="Code (e.g. SUP-KE-09)" className="rounded border border-slate-300 px-2.5 py-1.5" required />
            <input value={taxPin} onChange={(e) => setTaxPin(e.target.value)} placeholder="KRA PIN (e.g. P051234567A)" className="rounded border border-slate-300 px-2.5 py-1.5" />
          </div>
          <input value={legalName} onChange={(e) => setLegalName(e.target.value)} placeholder="Legal Name" className="w-full rounded border border-slate-300 px-2.5 py-1.5" required />
          <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800">Onboard Supplier</button>
        </form>

        <form onSubmit={addBeneficiary} className="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5 text-xs">
          <h2 className="text-sm font-semibold">Add Payout Beneficiary (Human Only)</h2>
          <select value={benSupplierId} onChange={(e) => setBenSupplierId(e.target.value)} className="w-full rounded border border-slate-300 px-2.5 py-1.5">
            {suppliers.map((s) => <option key={s.id} value={s.id}>{s.supplier_code} — {s.legal_name}</option>)}
          </select>
          <div className="grid grid-cols-3 gap-2">
            <input value={acctLabel} onChange={(e) => setAcctLabel(e.target.value)} placeholder="Account Label" className="rounded border border-slate-300 px-2.5 py-1.5" required />
            <input value={acctNum} onChange={(e) => setAcctNum(e.target.value)} placeholder="Account Number" className="rounded border border-slate-300 px-2.5 py-1.5" required />
            <input value={bankCode} onChange={(e) => setBankCode(e.target.value)} placeholder="Bank/Paybill" className="rounded border border-slate-300 px-2.5 py-1.5" required />
          </div>
          <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800">Add Beneficiary</button>
        </form>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">Code</th>
              <th className="px-4 py-3">Legal Name</th>
              <th className="px-4 py-3">Tax PIN</th>
              <th className="px-4 py-3">KYB / Sanctions</th>
              <th className="px-4 py-3">Beneficiaries</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {suppliers.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-3 font-mono font-medium">{s.supplier_code}</td>
                <td className="px-4 py-3 font-medium">{s.legal_name}</td>
                <td className="px-4 py-3 font-mono">{s.tax_pin || "—"}</td>
                <td className="px-4 py-3 space-x-1"><StatusBadge value={s.kyb_status} /><StatusBadge value={s.sanctions_status} /></td>
                <td className="px-4 py-3 space-y-1">
                  {s.beneficiaries.map((b) => (
                    <div key={b.id} className="flex items-center gap-2">
                      <span>{b.account_label} ({b.rail_type})</span>
                      <StatusBadge value={b.verification_status} />
                      {b.verification_status === "pending" && (
                        <button onClick={() => verifyBeneficiary(b.id)} className="rounded bg-emerald-600 px-2 py-0.5 text-[11px] text-white">Verify</button>
                      )}
                    </div>
                  ))}
                  {s.beneficiaries.length === 0 && <span className="text-slate-400">None</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
