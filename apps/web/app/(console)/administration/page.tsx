"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface Org {
  id: string;
  name: string;
  slug: string;
  country_code: string;
  base_currency: string;
  supported_currencies: string[];
}

interface Dept {
  id: string;
  code: string;
  name: string;
  cost_center: string;
  budget_allocated: string;
  budget_currency: string;
}

interface UserItem {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  status: string;
}

export default function AdministrationPage() {
  const [org, setOrg] = useState<Org | null>(null);
  const [depts, setDepts] = useState<Dept[]>([]);
  const [users, setUsers] = useState<UserItem[]>([]);

  useEffect(() => {
    Promise.all([
      apiFetch<Org>("/organisations/current"),
      apiFetch<Dept[]>("/departments"),
      apiFetch<UserItem[]>("/users"),
    ])
      .then(([o, d, u]) => {
        setOrg(o);
        setDepts(d);
        setUsers(u);
      })
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Enterprise Administration</h1>
        <p className="text-xs text-slate-500">Tenant settings, departments, cost centers, and RBAC users.</p>
      </div>

      {org && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs text-xs space-y-1">
          <div className="text-sm font-semibold">{org.name}</div>
          <div className="text-slate-600">
            Slug: <span className="font-mono">{org.slug}</span> · Country: {org.country_code} · Base Currency:{" "}
            {org.base_currency} · Supported: {org.supported_currencies.join(", ")}
          </div>
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold mb-3">Departments &amp; Cost Centers</h2>
          <div className="space-y-2 text-xs">
            {depts.map((d) => (
              <div key={d.id} className="flex justify-between border-b border-slate-100 py-1.5">
                <span>{d.code} — {d.name} ({d.cost_center})</span>
                <span className="font-mono">{d.budget_currency} {Number(d.budget_allocated).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold mb-3">Users &amp; Roles</h2>
          <div className="space-y-2 text-xs">
            {users.map((u) => (
              <div key={u.id} className="flex justify-between border-b border-slate-100 py-1.5">
                <span>{u.full_name} ({u.email})</span>
                <span className="font-mono text-slate-600">{u.roles.join(", ")}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
