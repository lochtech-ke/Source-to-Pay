"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

interface PolicyItem {
  id: string;
  policy_code: string;
  name: string;
  version: number;
  engine_type: string;
  is_active: boolean;
}

interface DecisionItem {
  id: string;
  decision_reference: string;
  policy_version: number;
  subject_type: string;
  outcome: string;
  reason_codes: string[];
  decided_at: string;
}

export default function PoliciesPage() {
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [decisions, setDecisions] = useState<DecisionItem[]>([]);

  useEffect(() => {
    Promise.all([
      apiFetch<PolicyItem[]>("/policies"),
      apiFetch<DecisionItem[]>("/policies/decisions"),
    ])
      .then(([p, d]) => {
        setPolicies(p);
        setDecisions(d);
      })
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Independent Policy Engine</h1>
        <p className="text-xs text-slate-500">Versioned governance policies and fail-closed decision records.</p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
        <h2 className="text-sm font-semibold">Active Policies</h2>
        {policies.map((p) => (
          <div key={p.id} className="flex items-center justify-between border-b border-slate-100 py-2 text-xs">
            <div>
              <span className="font-mono font-semibold">{p.policy_code}</span> · {p.name} (v{p.version})
            </div>
            <StatusBadge value={p.is_active ? "active" : "inactive"} />
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold">Policy Decisions</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">Decision Ref</th>
              <th className="px-4 py-3">Subject</th>
              <th className="px-4 py-3">Policy Ver</th>
              <th className="px-4 py-3">Outcome</th>
              <th className="px-4 py-3">Reason Codes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {decisions.map((d) => (
              <tr key={d.id}>
                <td className="px-4 py-3 font-mono">{d.decision_reference}</td>
                <td className="px-4 py-3">{d.subject_type}</td>
                <td className="px-4 py-3">v{d.policy_version}</td>
                <td className="px-4 py-3"><StatusBadge value={d.outcome} /></td>
                <td className="px-4 py-3 font-mono text-slate-600">{d.reason_codes.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
