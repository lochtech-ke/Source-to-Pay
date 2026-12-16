"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Requisition } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

interface Department {
  id: string;
  code: string;
  name: string;
}

interface ApprovalItem {
  id: string;
  subject_type: string;
  subject_id: string;
  required_role: string;
  decision: string;
}

export default function ProcurementPage() {
  const [reqs, setReqs] = useState<Requisition[]>([]);
  const [depts, setDepts] = useState<Department[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [deptId, setDeptId] = useState("");
  const [rawPrompt, setRawPrompt] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    const qs = new URLSearchParams();
    if (statusFilter) qs.set("status", statusFilter);
    if (deptId) qs.set("department_id", deptId);
    const [r, d, a] = await Promise.all([
      apiFetch<Requisition[]>(`/procurement/requisitions?${qs.toString()}`),
      apiFetch<Department[]>("/departments"),
      apiFetch<ApprovalItem[]>("/approvals"),
    ]);
    setReqs(r);
    setDepts(d);
    setApprovals(a);
    if (!deptId && d.length > 0) setDeptId(d[0].id);
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, [statusFilter]);

  async function submitNLRequest(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/procurement/requisitions", {
        method: "POST",
        body: JSON.stringify({ department_id: deptId, raw_prompt: rawPrompt }),
      });
      setRawPrompt("");
      setMsg("Requisition structured, classified, and policy-checked.");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Request failed");
    }
  }

  async function decideApproval(approvalId: string, approved: boolean) {
    try {
      await apiFetch(`/approvals/${approvalId}/decide`, {
        method: "POST",
        body: JSON.stringify({ approved, comment: approved ? "Approved via console" : "Rejected via console" }),
      });
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Approval failed");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Procurement Workspace</h1>
          <p className="text-xs text-slate-500">Create natural-language requisitions, inspect policy verdicts, and manage approvals.</p>
        </div>
      </div>

      <form onSubmit={submitNLRequest} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
        <h2 className="text-sm font-semibold text-slate-900">New Procurement Request (Agent-Assisted Intake)</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <select
            value={deptId}
            onChange={(e) => setDeptId(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
          >
            {depts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.code} — {d.name}
              </option>
            ))}
          </select>
          <input
            value={rawPrompt}
            onChange={(e) => setRawPrompt(e.target.value)}
            placeholder="e.g. Procure 50 boxes of A4 paper for KES 60000"
            className="md:col-span-2 rounded-lg border border-slate-300 px-3 py-2 text-xs"
            required
          />
        </div>
        <div className="flex items-center justify-between">
          <button
            type="submit"
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            Create Requisition
          </button>
          {msg && <span className="text-xs text-sky-700">{msg}</span>}
        </div>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Requisitions</h2>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded border border-slate-300 px-2.5 py-1 text-xs"
          >
            <option value="">All statuses</option>
            <option value="validated">validated</option>
            <option value="sourcing">sourcing</option>
            <option value="pending_approval">pending_approval</option>
            <option value="po_issued">po_issued</option>
          </select>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-3">Reference</th>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Qty</th>
                <th className="px-4 py-3">Est. Value</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {reqs.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono font-medium">{r.reference}</td>
                  <td className="px-4 py-3">{r.title}</td>
                  <td className="px-4 py-3">{r.category_name}</td>
                  <td className="px-4 py-3">{r.quantity}</td>
                  <td className="px-4 py-3">
                    {r.currency} {Number(r.estimated_amount).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge value={r.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Approval Queue (Segregation of Duties Enforced)</h2>
        </div>
        <div className="divide-y divide-slate-200">
          {approvals.map((a) => (
            <div key={a.id} className="flex items-center justify-between px-5 py-3 text-xs">
              <div>
                <span className="font-semibold">{a.subject_type}</span> · Role required: {a.required_role}
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge value={a.decision} />
                {a.decision === "pending" && (
                  <>
                    <button
                      onClick={() => decideApproval(a.id, true)}
                      className="rounded bg-emerald-600 px-2.5 py-1 text-white hover:bg-emerald-700"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => decideApproval(a.id, false)}
                      className="rounded bg-rose-600 px-2.5 py-1 text-white hover:bg-rose-700"
                    >
                      Reject
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
