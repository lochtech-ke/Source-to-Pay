"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { PurchaseOrder } from "@/types/procura";
import { StatusBadge } from "@/components/StatusBadge";

export default function PurchaseOrdersPage() {
  const [pos, setPos] = useState<PurchaseOrder[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    setPos(await apiFetch<PurchaseOrder[]>("/purchase-orders"));
  }

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  async function recordReceipt(po: PurchaseOrder) {
    setMsg(null);
    try {
      await apiFetch("/goods-receipts", {
        method: "POST",
        body: JSON.stringify({
          purchase_order_id: po.id,
          quantity_received: po.quantity,
          quality_accepted: true,
          notes: "Full delivery inspected and accepted via console",
        }),
      });
      setMsg(`Goods receipt recorded for ${po.po_number}.`);
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to record goods receipt");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Purchase Orders &amp; Goods Receipts</h1>
        <p className="text-xs text-slate-500">Approved purchase commitments and authorised receiving confirmations.</p>
      </div>
      {msg && <div className="rounded bg-sky-50 border border-sky-200 px-3 py-2 text-xs text-sky-800">{msg}</div>}
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">PO Number</th>
              <th className="px-4 py-3">Quantity</th>
              <th className="px-4 py-3">Unit Price</th>
              <th className="px-4 py-3">Total Amount</th>
              <th className="px-4 py-3">Terms</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {pos.map((po) => (
              <tr key={po.id}>
                <td className="px-4 py-3 font-mono font-medium">{po.po_number}</td>
                <td className="px-4 py-3">{po.quantity}</td>
                <td className="px-4 py-3">{po.currency} {Number(po.unit_price).toLocaleString()}</td>
                <td className="px-4 py-3 font-medium">{po.currency} {Number(po.total_amount).toLocaleString()}</td>
                <td className="px-4 py-3">Net {po.payment_terms_days}</td>
                <td className="px-4 py-3"><StatusBadge value={po.status} /></td>
                <td className="px-4 py-3">
                  {po.status === "issued" && (
                    <button
                      onClick={() => recordReceipt(po)}
                      className="rounded bg-slate-900 px-2.5 py-1 text-white hover:bg-slate-800"
                    >
                      Confirm Receipt
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
