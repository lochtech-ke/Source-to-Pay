"use client";

import React from "react";

const TONES: Record<string, string> = {
  active: "bg-emerald-50 text-emerald-700 border-emerald-200",
  verified: "bg-emerald-50 text-emerald-700 border-emerald-200",
  clear: "bg-emerald-50 text-emerald-700 border-emerald-200",
  matched: "bg-emerald-50 text-emerald-700 border-emerald-200",
  SETTLED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
  allow: "bg-emerald-50 text-emerald-700 border-emerald-200",
  issued: "bg-sky-50 text-sky-700 border-sky-200",
  validated: "bg-sky-50 text-sky-700 border-sky-200",
  READY_FOR_EXECUTION: "bg-sky-50 text-sky-700 border-sky-200",
  pending: "bg-amber-50 text-amber-800 border-amber-200",
  PENDING_APPROVAL: "bg-amber-50 text-amber-800 border-amber-200",
  pending_approval: "bg-amber-50 text-amber-800 border-amber-200",
  step_up: "bg-amber-50 text-amber-800 border-amber-200",
  UNDER_INVESTIGATION: "bg-orange-50 text-orange-800 border-orange-200",
  discrepancy: "bg-rose-50 text-rose-700 border-rose-200",
  revoked: "bg-rose-50 text-rose-700 border-rose-200",
  suspended: "bg-rose-50 text-rose-700 border-rose-200",
  REJECTED: "bg-rose-50 text-rose-700 border-rose-200",
  FAILED: "bg-rose-50 text-rose-700 border-rose-200",
  DENY: "bg-rose-50 text-rose-700 border-rose-200",
  PERMIT: "bg-emerald-50 text-emerald-700 border-emerald-200",
};

export function StatusBadge({ value }: { value: string }) {
  const cls = TONES[value] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      {value}
    </span>
  );
}
