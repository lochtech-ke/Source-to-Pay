"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { AgentRecord, MandateRecord } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

export default function MandatesPage() {
  const [mandates, setMandates] = useState<MandateRecord[]>([]);
  const [agents, setAgents] = useState<AgentRecord[]>([]);
  const [agentId, setAgentId] = useState("");
  const [maxPerTx, setMaxPerTx] = useState("250000.00");
  const [dailyLimit, setDailyLimit] = useState("500000.00");
  const [aggLimit, setAggLimit] = useState("2000000.00");
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    const [m, a] = await Promise.all([
      apiFetch<MandateRecord[]>("/mandates"),
      apiFetch<AgentRecord[]>("/agents"),
    ]);
    setMandates(m);
    setAgents(a);
    if (!agentId && a.length > 0) setAgentId(a[0].id);
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  async function issueMandate(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/mandates", {
        method: "POST",
        body: JSON.stringify({
          agent_id: agentId,
          permitted_categories: ["office_supplies", "it_equipment"],
          permitted_currencies: ["KES", "USD"],
          permitted_rails: ["local_sandbox"],
          permitted_countries: ["KE"],
          limits: {
            currency: "KES",
            max_per_transaction: maxPerTx,
            daily_limit: dailyLimit,
            monthly_limit: aggLimit,
            aggregate_exposure_limit: aggLimit,
            step_up_threshold: maxPerTx,
          },
        }),
      });
      setMsg("Signed mandate issued.");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Issue mandate failed");
    }
  }

  async function revokeMandate(id: string) {
    try {
      await apiFetch(`/mandates/${id}/revoke`, {
        method: "POST",
        body: JSON.stringify({ reason: "Revoked by enterprise administrator via console" }),
      });
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Revoke failed");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Authority &amp; Mandates</h1>
        <p className="text-xs text-slate-500">Signed, versioned, revocable delegations of spending authority.</p>
      </div>
      {msg && <div className="rounded bg-sky-50 border border-sky-200 px-3 py-2 text-xs text-sky-800">{msg}</div>}

      <form onSubmit={issueMandate} className="rounded-xl border border-slate-200 bg-white p-4 grid gap-2.5 md:grid-cols-5 text-xs">
        <select value={agentId} onChange={(e) => setAgentId(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5">
          {agents.map((a) => <option key={a.id} value={a.id}>{a.agent_code} — {a.name}</option>)}
        </select>
        <input value={maxPerTx} onChange={(e) => setMaxPerTx(e.target.value)} placeholder="Max/Txn KES" className="rounded border border-slate-300 px-2.5 py-1.5" required />
        <input value={dailyLimit} onChange={(e) => setDailyLimit(e.target.value)} placeholder="Daily Limit KES" className="rounded border border-slate-300 px-2.5 py-1.5" required />
        <input value={aggLimit} onChange={(e) => setAggLimit(e.target.value)} placeholder="Aggregate Cap KES" className="rounded border border-slate-300 px-2.5 py-1.5" required />
        <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800">Issue Mandate</button>
      </form>

      <div className="space-y-4">
        {mandates.map((m) => (
          <div key={m.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <span className="font-mono text-sm font-semibold">{m.mandate_reference}</span>
                <span className="ml-2 text-xs text-slate-500">v{m.version}</span>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge value={m.status} />
                {m.status === "active" && (
                  <button
                    onClick={() => revokeMandate(m.id)}
                    className="rounded bg-rose-600 px-2.5 py-1 text-xs text-white hover:bg-rose-700"
                  >
                    Revoke Immediately
                  </button>
                )}
              </div>
            </div>
            {m.limits && (
              <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-4 bg-slate-50 rounded-lg p-3">
                <div>Max/Txn: {m.limits.currency} {Number(m.limits.max_per_transaction).toLocaleString()}</div>
                <div>Daily Cap: {m.limits.currency} {Number(m.limits.daily_limit).toLocaleString()}</div>
                <div>Monthly Cap: {m.limits.currency} {Number(m.limits.monthly_limit).toLocaleString()}</div>
                <div>Aggregate Exposure: {m.limits.currency} {Number(m.limits.aggregate_exposure_limit).toLocaleString()}</div>
              </div>
            )}
            <div className="text-xs text-slate-600">
              Categories: {m.permitted_categories.join(", ")} · Rails: {m.permitted_rails.join(", ")} · Countries:{" "}
              {m.permitted_countries.join(", ")}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
