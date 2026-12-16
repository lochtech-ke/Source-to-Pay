"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { AuditEventRecord } from "@/types/procura";

export default function AuditPage() {
  const [events, setEvents] = useState<AuditEventRecord[]>([]);
  const [verifyRes, setVerifyRes] = useState<{ chain_valid: boolean; events_checked: number; error: string | null } | null>(null);

  useEffect(() => {
    apiFetch<AuditEventRecord[]>("/audit?limit=100").then(setEvents).catch(() => {});
  }, []);

  async function runVerify() {
    const res = await apiFetch<{ chain_valid: boolean; events_checked: number; error: string | null }>("/audit/verify");
    setVerifyRes(res);
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Tamper-Evident Audit Ledger</h1>
          <p className="text-xs text-slate-500">Hash-chained and HMAC-sealed event history across all four planes.</p>
        </div>
        <button
          onClick={runVerify}
          className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
        >
          Verify Hash Chain &amp; HMAC Seal
        </button>
      </div>

      {verifyRes && (
        <div
          className={`rounded-lg border px-4 py-3 text-xs font-medium ${
            verifyRes.chain_valid
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          {verifyRes.chain_valid
            ? `Audit integrity verified: ${verifyRes.events_checked} events checked with valid SHA-256 chain & HMAC seals.`
            : `Audit tampering detected (${verifyRes.error})`}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">Seq</th>
              <th className="px-4 py-3">Event</th>
              <th className="px-4 py-3">Actor</th>
              <th className="px-4 py-3">Resource</th>
              <th className="px-4 py-3">Hash</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {events.map((e) => (
              <tr key={e.id}>
                <td className="px-4 py-3 font-mono">#{e.seq_number}</td>
                <td className="px-4 py-3 font-medium">{e.event_type}</td>
                <td className="px-4 py-3 font-mono">{e.actor_type}:{e.actor_id.slice(0, 8)}</td>
                <td className="px-4 py-3">{e.resource_type}</td>
                <td className="px-4 py-3 font-mono text-slate-500">{e.event_hash.slice(0, 14)}...</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
