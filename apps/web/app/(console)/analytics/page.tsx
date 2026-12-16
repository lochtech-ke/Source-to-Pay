"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { OverviewMetrics } from "@/types/procura";

export default function AnalyticsPage() {
  const [m, setM] = useState<OverviewMetrics | null>(null);

  useEffect(() => {
    apiFetch<OverviewMetrics>("/analytics/overview").then(setM).catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Spend &amp; Operational Analytics</h1>
        <p className="text-xs text-slate-500">Live treasury exposure, utilisation, and cycle metrics computed from backend records.</p>
      </div>
      {m && (
        <div className="grid gap-4 md:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-xs text-slate-500">Allocated Enterprise Budget</div>
            <div className="mt-2 text-2xl font-semibold">KES {Number(m.total_budget_allocated).toLocaleString()}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-xs text-slate-500">Reserved &amp; Committed Exposure</div>
            <div className="mt-2 text-2xl font-semibold">KES {Number(m.budget_committed).toLocaleString()}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-xs text-slate-500">Settled Spend</div>
            <div className="mt-2 text-2xl font-semibold">KES {Number(m.total_procurement_spend).toLocaleString()}</div>
          </div>
        </div>
      )}
    </div>
  );
}
