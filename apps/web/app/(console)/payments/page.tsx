"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Transaction } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

interface TimelineData {
  transaction_reference: string;
  state: string;
  provider_reference: string | null;
  attempts: { attempt_number: number; adapter_name: string; is_sandbox: boolean; status: string; provider_reference: string | null }[];
  audit_events: { seq_number: number; event_type: string; actor_type: string; actor_id: string; created_at: string }[];
}

export default function PaymentsPage() {
  const [txs, setTxs] = useState<Transaction[]>([]);
  const [timeline, setTimeline] = useState<TimelineData | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    setTxs(await apiFetch<Transaction[]>("/transactions"));
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  async function openTimeline(id: string) {
    setTimeline(await apiFetch<TimelineData>(`/transactions/${id}/timeline`));
  }

  async function executeSandbox(id: string, outcome: "settled" | "timeout" = "settled") {
    setMsg(null);
    try {
      await apiFetch(`/transactions/${id}/execute`, { method: "POST", body: JSON.stringify({ simulate_outcome: outcome }) });
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Execution failed");
    }
  }

  async function approveTx(id: string) {
    setMsg(null);
    try {
      await apiFetch(`/transactions/${id}/approve`, { method: "POST", body: JSON.stringify({ approved: true, comment: "Approved via Finance Console" }) });
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Approval failed");
    }
  }

  async function inquireTx(id: string) {
    setMsg(null);
    try {
      await apiFetch(`/transactions/${id}/inquire`, { method: "POST" });
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Inquiry failed");
    }
  }

  async function reconcileTx(id: string) {
    setMsg(null);
    try {
      await apiFetch(`/reconciliation/${id}`, { method: "POST" });
      setMsg("Transaction reconciled against invoice and PO.");
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Reconciliation failed");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Finance &amp; Payment Console</h1>
        <p className="text-xs text-slate-500">
          Authorised transactions, sandbox execution controls, timeout inquiry recovery, reconciliation, and immutable evidence timelines.
        </p>
      </div>
      {msg && <div className="rounded bg-sky-50 border border-sky-200 px-3 py-2 text-xs text-sky-800">{msg}</div>}
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">Transaction Ref</th>
              <th className="px-4 py-3">Amount</th>
              <th className="px-4 py-3">Rail</th>
              <th className="px-4 py-3">Mandate Ver</th>
              <th className="px-4 py-3">Provider Ref</th>
              <th className="px-4 py-3">State</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {txs.map((tx) => (
              <tr key={tx.id}>
                <td className="px-4 py-3 font-mono font-medium">{tx.transaction_reference}</td>
                <td className="px-4 py-3">{tx.currency} {Number(tx.amount).toLocaleString()}</td>
                <td className="px-4 py-3">{tx.rail_type}</td>
                <td className="px-4 py-3">v{tx.mandate_version}</td>
                <td className="px-4 py-3 font-mono">{tx.provider_reference || "—"}</td>
                <td className="px-4 py-3"><StatusBadge value={tx.state} /></td>
                <td className="px-4 py-3 flex flex-wrap gap-1.5">
                  <button
                    onClick={() => openTimeline(tx.id)}
                    className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-50"
                  >
                    Timeline
                  </button>
                  {tx.state === "PENDING_APPROVAL" && (
                    <button onClick={() => approveTx(tx.id)} className="rounded bg-emerald-600 px-2 py-1 text-white">
                      Approve
                    </button>
                  )}
                  {tx.state === "READY_FOR_EXECUTION" && (
                    <>
                      <button onClick={() => executeSandbox(tx.id, "settled")} className="rounded bg-slate-900 px-2 py-1 text-white">
                        Execute (Sandbox)
                      </button>
                      <button onClick={() => executeSandbox(tx.id, "timeout")} className="rounded bg-amber-600 px-2 py-1 text-white">
                        Sim Timeout
                      </button>
                    </>
                  )}
                  {tx.state === "UNDER_INVESTIGATION" && (
                    <button onClick={() => inquireTx(tx.id)} className="rounded bg-sky-600 px-2 py-1 text-white">
                      Inquire Status
                    </button>
                  )}
                  {tx.state === "SETTLED" && (
                    <button onClick={() => reconcileTx(tx.id)} className="rounded border border-emerald-300 bg-emerald-50 px-2 py-1 text-emerald-800">
                      Reconcile
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {timeline && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">
              Evidence Timeline — <span className="font-mono">{timeline.transaction_reference}</span>
            </h2>
            <StatusBadge value={timeline.state} />
          </div>
          <div className="space-y-2 text-xs">
            {timeline.attempts.map((a) => (
              <div key={a.attempt_number} className="rounded bg-amber-50 border border-amber-200 px-3 py-2">
                Attempt #{a.attempt_number} · Adapter: {a.adapter_name} ({a.is_sandbox ? "SANDBOX SIMULATOR" : "LIVE"}) · Status: {a.status} · Ref: {a.provider_reference}
              </div>
            ))}
            {timeline.audit_events.map((ev) => (
              <div key={ev.seq_number} className="flex justify-between border-b border-slate-100 py-1.5">
                <span className="font-mono">#{ev.seq_number} {ev.event_type}</span>
                <span className="text-slate-500">{ev.actor_type}: {ev.actor_id}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
