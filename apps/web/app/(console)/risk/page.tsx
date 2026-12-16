"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

interface RiskItem {
  id: string;
  subject_type: string;
  subject_id: string;
  score: number;
  outcome: string;
  reasons: string[];
  evaluated_at: string;
}

interface DisputeItem {
  id: string;
  dispute_reference: string;
  dispute_type: string;
  claimed_amount: string;
  currency: string;
  status: string;
}

export default function RiskPage() {
  const [risks, setRisks] = useState<RiskItem[]>([]);
  const [disputes, setDisputes] = useState<DisputeItem[]>([]);

  useEffect(() => {
    Promise.all([
      apiFetch<RiskItem[]>("/risk/assessments"),
      apiFetch<DisputeItem[]>("/disputes"),
    ])
      .then(([r, d]) => {
        setRisks(r);
        setDisputes(d);
      })
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Risk &amp; Compliance</h1>
        <p className="text-xs text-slate-500">Explainable transaction risk assessments and dispute records.</p>
      </div>
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold">Risk Assessments</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">Subject</th>
              <th className="px-4 py-3">Score</th>
              <th className="px-4 py-3">Outcome</th>
              <th className="px-4 py-3">Explainable Signals</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {risks.map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-3 font-mono">{r.subject_id}</td>
                <td className="px-4 py-3 font-semibold">{r.score} / 100</td>
                <td className="px-4 py-3"><StatusBadge value={r.outcome} /></td>
                <td className="px-4 py-3">{r.reasons.join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-sm font-semibold">Dispute Desk ({disputes.length})</h2>
        {disputes.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">No open payment disputes.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-xs">
            {disputes.map((d) => (
              <li key={d.id} className="flex justify-between border-b border-slate-100 py-1.5">
                <span className="font-mono">{d.dispute_reference} · {d.dispute_type}</span>
                <StatusBadge value={d.status} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
