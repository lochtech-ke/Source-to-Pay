"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { AgentRecord } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

export default function AgentsPage() {
  const [agents, setAgents] = useState<AgentRecord[]>([]);
  const [agentCode, setAgentCode] = useState("");
  const [name, setName] = useState("");
  const [classification, setClassification] = useState("procurement");
  const [autonomy, setAutonomy] = useState("L2");
  const [oneTimeSecret, setOneTimeSecret] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    setAgents(await apiFetch<AgentRecord[]>("/agents"));
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  async function registerAgent(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setOneTimeSecret(null);
    try {
      const res = await apiFetch<{ agent_code: string; bootstrap_secret: string; attestation_hash: string }>("/agents", {
        method: "POST",
        body: JSON.stringify({
          agent_code: agentCode,
          name,
          classification,
          autonomy_level: autonomy,
          capabilities: ["requisitions:read", "requisitions:write"],
        }),
      });
      setOneTimeSecret(`Agent ${res.agent_code} secret (shown once): ${res.bootstrap_secret} | attestation: ${res.attestation_hash}`);
      setAgentCode("");
      setName("");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Registration failed");
    }
  }

  async function rotateKey(id: string) {
    setOneTimeSecret(null);
    try {
      const res = await apiFetch<{ key_id: number; bootstrap_secret: string }>(`/agents/${id}/rotate-key`, { method: "POST" });
      setOneTimeSecret(`Rotated to key_id=${res.key_id}. New secret (shown once): ${res.bootstrap_secret}`);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Key rotation failed");
    }
  }

  async function setStatus(id: string, status: "active" | "suspended" | "revoked") {
    try {
      await apiFetch(`/agents/${id}/status`, {
        method: "POST",
        body: JSON.stringify({ status, reason: `Updated to ${status} via console` }),
      });
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Status update failed");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Agent Management Console</h1>
        <p className="text-xs text-slate-500">Registered AI agents, runtime attestations, key rotation, and kill-switch controls.</p>
      </div>
      {msg && <div className="text-xs text-rose-600">{msg}</div>}
      {oneTimeSecret && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 font-mono text-xs text-amber-900">
          {oneTimeSecret}
        </div>
      )}

      <form onSubmit={registerAgent} className="rounded-xl border border-slate-200 bg-white p-4 grid gap-2.5 md:grid-cols-5 text-xs">
        <input value={agentCode} onChange={(e) => setAgentCode(e.target.value)} placeholder="Code (e.g. PROC-02)" className="rounded border border-slate-300 px-2.5 py-1.5" required />
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Agent Name" className="rounded border border-slate-300 px-2.5 py-1.5" required />
        <select value={classification} onChange={(e) => setClassification(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5">
          <option value="procurement">procurement</option>
          <option value="sourcing">sourcing</option>
          <option value="invoice">invoice</option>
          <option value="payment_reconciliation">payment_reconciliation</option>
        </select>
        <select value={autonomy} onChange={(e) => setAutonomy(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5">
          <option value="L0">L0 (Advise only)</option>
          <option value="L1">L1 (Prepare + human approve)</option>
          <option value="L2">L2 (Auto-execute in mandate)</option>
        </select>
        <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800">Register Agent</button>
      </form>

      <div className="grid gap-4 md:grid-cols-2">
        {agents.map((a) => (
          <div key={a.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono text-xs text-slate-500">{a.agent_code} · {a.classification}</div>
                <h2 className="text-sm font-semibold text-slate-900">{a.name}</h2>
              </div>
              <StatusBadge value={a.status} />
            </div>
            <div className="text-xs text-slate-600">
              Autonomy: <span className="font-semibold">{a.autonomy_level}</span> · Attestation:{" "}
              <span className="font-mono">{a.attestation_hash.slice(0, 12)}...</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {a.capabilities.map((c) => (
                <span key={c} className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                  {c}
                </span>
              ))}
            </div>
            <div className="flex gap-2 pt-1 text-xs">
              <button onClick={() => rotateKey(a.id)} className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50">
                Rotate Key
              </button>
              {a.status === "active" ? (
                <button
                  onClick={() => setStatus(a.id, "suspended")}
                  className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-amber-800 hover:bg-amber-100"
                >
                  Suspend
                </button>
              ) : a.status === "suspended" ? (
                <button
                  onClick={() => setStatus(a.id, "active")}
                  className="rounded border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-emerald-800 hover:bg-emerald-100"
                >
                  Reactivate
                </button>
              ) : null}
              {a.status !== "revoked" && (
                <button
                  onClick={() => setStatus(a.id, "revoked")}
                  className="rounded border border-rose-300 bg-rose-50 px-2.5 py-1 text-rose-700 hover:bg-rose-100"
                >
                  Revoke
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
