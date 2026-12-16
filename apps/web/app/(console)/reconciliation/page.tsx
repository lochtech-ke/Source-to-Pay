"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

interface ReconItem {
  id: string;
  provider_reference: string;
  expected_amount: string;
  settled_amount: string;
  variance_amount: string;
  currency: string;
  status: string;
  journal_entries: { account: string; amount: string; currency: string }[];
}

export default function ReconciliationPage() {
  const [records, setRecords] = useState<ReconItem[]>([]);

  useEffect(() => {
    apiFetch<ReconItem[]>("/reconciliation").then(setRecords).catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Financial Reconciliation</h1>
        <p className="text-xs text-slate-500">Settlement matching and generated general ledger journal entries.</p>
      </div>
      <div className="space-y-4">
        {records.map((r) => (
          <div key={r.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <div className="font-mono text-xs font-semibold">Provider Ref: {r.provider_reference}</div>
              <StatusBadge value={r.status} />
            </div>
            <div className="text-xs text-slate-600">
              Expected: {r.currency} {Number(r.expected_amount).toLocaleString()} · Settled: {r.currency}{" "}
              {Number(r.settled_amount).toLocaleString()} · Variance: {r.currency} {r.variance_amount}
            </div>
            <div className="rounded bg-slate-50 p-3 text-xs space-y-1">
              {r.journal_entries.map((j, idx) => (
                <div key={idx} className="flex justify-between font-mono">
                  <span>{j.account}</span>
                  <span>{j.currency} {Number(j.amount).toLocaleString()}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
