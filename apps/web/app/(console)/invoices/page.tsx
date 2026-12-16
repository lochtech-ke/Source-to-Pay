"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Invoice } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

export default function InvoicesPage() {
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    const data = await apiFetch<Invoice[]>("/invoices");
    setInvoices(data);
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  async function approveException(id: string) {
    try {
      await apiFetch(`/invoices/${id}/approve-exception`, {
        method: "POST",
        body: JSON.stringify({ comment: "Exception reviewed and approved by finance" }),
      });
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Failed");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Invoices &amp; Three-Way Matching</h1>
        <p className="text-xs text-slate-500">Duplicate protection, beneficiary verification, and PO/GRN matching.</p>
      </div>
      {msg && <div className="text-xs text-rose-600">{msg}</div>}
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">Invoice #</th>
              <th className="px-4 py-3">Total</th>
              <th className="px-4 py-3">Extractor</th>
              <th className="px-4 py-3">3-Way Match</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {invoices.map((inv) => (
              <tr key={inv.id}>
                <td className="px-4 py-3 font-mono font-medium">{inv.invoice_number}</td>
                <td className="px-4 py-3">{inv.currency} {Number(inv.total_amount).toLocaleString()}</td>
                <td className="px-4 py-3">{inv.extraction_provider}</td>
                <td className="px-4 py-3"><StatusBadge value={inv.three_way_match_status} /></td>
                <td className="px-4 py-3"><StatusBadge value={inv.status} /></td>
                <td className="px-4 py-3">
                  {inv.three_way_match_status === "discrepancy" && (
                    <button
                      onClick={() => approveException(inv.id)}
                      className="rounded bg-amber-600 px-2.5 py-1 text-white hover:bg-amber-700"
                    >
                      Approve Exception
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
