"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { OverviewMetrics, Transaction } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

export default function OverviewPage() {
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [txs, setTxs] = useState<Transaction[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<OverviewMetrics>("/analytics/overview"),
      apiFetch<Transaction[]>("/transactions"),
    ])
      .then(([m, t]) => {
        setMetrics(m);
        setTxs(t.slice(0, 8));
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  if (error) return <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>;
  if (!metrics) return <div className="text-sm text-slate-500">Loading financial overview...</div>;

  const cards = [
    { label: "Total Settled Spend", value: `KES ${Number(metrics.total_procurement_spend).toLocaleString()}` },
    { label: "Budget Utilisation", value: `${metrics.budget_utilisation_pct}%` },
    { label: "Outstanding POs", value: String(metrics.outstanding_purchase_orders) },
    { label: "Pending Requisitions", value: String(metrics.pending_procurement_requests) },
    { label: "Outstanding Invoices", value: String(metrics.outstanding_invoices) },
    { label: "Awaiting Payment Approval", value: String(metrics.payments_awaiting_approval) },
    { label: "Payments Processing", value: String(metrics.payments_processing) },
    { label: "Settled Payments", value: String(metrics.settled_payments) },
    { label: "Active Agents", value: String(metrics.active_agents) },
    { label: "Open Exceptions", value: String(metrics.open_exceptions) },
    { label: "Flagged Suppliers", value: String(metrics.flagged_suppliers) },
    { label: "Pending Approvals", value: String(metrics.pending_approvals) },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Executive Overview</h1>
        <p className="text-xs text-slate-500">
          Real-time metrics computed directly from authoritative procurement, budget, and transaction tables.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {cards.map((c) => (
          <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <div className="text-xs font-medium text-slate-500">{c.label}</div>
            <div className="mt-2 text-lg font-semibold text-slate-900">{c.value}</div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Enterprise Budget Utilisation</h2>
            <p className="text-xs text-slate-500">
              Committed KES {Number(metrics.budget_committed).toLocaleString()} of KES{" "}
              {Number(metrics.total_budget_allocated).toLocaleString()}
            </p>
          </div>
          <span className="text-sm font-semibold text-slate-800">{metrics.budget_utilisation_pct}%</span>
        </div>
        <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className="h-full bg-sky-600 transition-all"
            style={{ width: `${Math.min(metrics.budget_utilisation_pct, 100)}%` }}
          />
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Recent Financial Transactions</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-3">Reference</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Rail</th>
                <th className="px-4 py-3">Provider Ref</th>
                <th className="px-4 py-3">State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {txs.map((tx) => (
                <tr key={tx.id}>
                  <td className="px-4 py-3 font-mono font-medium">{tx.transaction_reference}</td>
                  <td className="px-4 py-3">
                    {tx.currency} {Number(tx.amount).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">{tx.rail_type}</td>
                  <td className="px-4 py-3 font-mono text-slate-600">{tx.provider_reference || "—"}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={tx.state} />
                  </td>
                </tr>
              ))}
              {txs.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                    No transactions recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
