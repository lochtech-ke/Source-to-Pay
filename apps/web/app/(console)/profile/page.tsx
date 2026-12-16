"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

interface ClientProfile {
  id: string;
  organisation_id: string;
  organisation_name: string;
  organisation_slug: string;
  country_code: string;
  base_currency: string;
  department_id: string | null;
  department_name: string | null;
  cost_center: string | null;
  department_budget_allocated: string | null;
  email: string;
  full_name: string;
  job_title: string | null;
  phone: string | null;
  preferred_currency: string;
  preferred_language: string;
  status: string;
  roles: string[];
  permissions: string[];
  created_at: string;
}

interface ConsentItem {
  id: string;
  purpose: string;
  terms_version: string;
  evidence_hash: string;
  granted_at: string;
  expires_at: string;
  revoked_at: string | null;
}

export default function ProfilePage() {
  const [profile, setProfile] = useState<ClientProfile | null>(null);
  const [consents, setConsents] = useState<ConsentItem[]>([]);
  const [fullName, setFullName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [phone, setPhone] = useState("");
  const [currency, setCurrency] = useState("KES");
  const [language, setLanguage] = useState("en");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [consentPurpose, setConsentPurpose] = useState("share_data_with_suppliers");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function load() {
    const [p, c] = await Promise.all([
      apiFetch<ClientProfile>("/users/me"),
      apiFetch<ConsentItem[]>("/consents"),
    ]);
    setProfile(p);
    setConsents(c);
    setFullName(p.full_name);
    setJobTitle(p.job_title || "");
    setPhone(p.phone || "");
    setCurrency(p.preferred_currency);
    setLanguage(p.preferred_language);
  }

  useEffect(() => {
    load().catch((e) => setErr(e instanceof Error ? e.message : "Failed to load profile"));
  }, []);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      const updated = await apiFetch<ClientProfile>("/users/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName,
          job_title: jobTitle || null,
          phone: phone || null,
          preferred_currency: currency,
          preferred_language: language,
        }),
      });
      setProfile(updated);
      setMsg("Client profile updated and logged to audit trail.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Profile update failed");
    }
  }

  async function changePassword(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await apiFetch("/users/me/password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setMsg("Password updated.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Password update failed");
    }
  }

  async function grantConsent(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await apiFetch("/consents", {
        method: "POST",
        body: JSON.stringify({ purpose: consentPurpose, terms_version: "1.0" }),
      });
      setMsg(`Consent granted for '${consentPurpose}'.`);
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to grant consent");
    }
  }

  async function revokeConsent(id: string) {
    setMsg(null);
    setErr(null);
    try {
      await apiFetch(`/consents/${id}/revoke`, { method: "POST" });
      setMsg("Consent revoked.");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to revoke consent");
    }
  }

  if (!profile) {
    return err ? (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{err}</div>
    ) : (
      <div className="text-sm text-slate-500">Loading client user profile...</div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Client User Profile</h1>
          <p className="text-xs text-slate-500">
            Enterprise identity, department cost center, RBAC authority, security credentials, and principal consents.
          </p>
        </div>
        <StatusBadge value={profile.status} />
      </div>

      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">{msg}</div>}
      {err && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{err}</div>}

      <div className="grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-slate-900">Enterprise &amp; Department Context</h2>
          <div className="grid grid-cols-2 gap-2 text-slate-700">
            <div><span className="text-slate-500">Organisation:</span> {profile.organisation_name}</div>
            <div><span className="text-slate-500">Tenant Slug:</span> <span className="font-mono">{profile.organisation_slug}</span></div>
            <div><span className="text-slate-500">Country:</span> {profile.country_code}</div>
            <div><span className="text-slate-500">Base Currency:</span> {profile.base_currency}</div>
            <div><span className="text-slate-500">Department:</span> {profile.department_name || "All / Corporate"}</div>
            <div><span className="text-slate-500">Cost Center:</span> <span className="font-mono">{profile.cost_center || "—"}</span></div>
          </div>
          <div className="pt-2 border-t border-slate-100">
            <div className="text-slate-500 mb-1.5">Assigned Roles</div>
            <div className="flex flex-wrap gap-1.5">
              {profile.roles.map((r) => (
                <span key={r} className="rounded-full bg-sky-50 border border-sky-200 px-2.5 py-0.5 font-mono text-[11px] text-sky-800">
                  {r}
                </span>
              ))}
            </div>
          </div>
          <div>
            <div className="text-slate-500 mb-1.5">Effective Permissions</div>
            <div className="flex flex-wrap gap-1">
              {profile.permissions.map((p) => (
                <span key={p} className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                  {p}
                </span>
              ))}
            </div>
          </div>
        </div>

        <form onSubmit={saveProfile} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-slate-900">Profile Details &amp; Preferences</h2>
          <div>
            <label className="block text-slate-600 mb-1">Email (Enterprise ID)</label>
            <input value={profile.email} disabled className="w-full rounded border border-slate-200 bg-slate-50 px-3 py-1.5 text-slate-500" />
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-slate-600 mb-1">Full Name</label>
              <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full rounded border border-slate-300 px-3 py-1.5" required />
            </div>
            <div>
              <label className="block text-slate-600 mb-1">Job Title</label>
              <input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="e.g. Head of Procurement" className="w-full rounded border border-slate-300 px-3 py-1.5" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2.5">
            <div>
              <label className="block text-slate-600 mb-1">Phone (Kenya +254)</label>
              <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+254700000000" className="w-full rounded border border-slate-300 px-3 py-1.5" />
            </div>
            <div>
              <label className="block text-slate-600 mb-1">Display Currency</label>
              <select value={currency} onChange={(e) => setCurrency(e.target.value)} className="w-full rounded border border-slate-300 px-2.5 py-1.5">
                <option value="KES">KES</option>
                <option value="USD">USD</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-600 mb-1">Language</label>
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="w-full rounded border border-slate-300 px-2.5 py-1.5">
                <option value="en">English (en)</option>
                <option value="sw">Kiswahili (sw)</option>
              </select>
            </div>
          </div>
          <button type="submit" className="rounded-lg bg-slate-900 px-4 py-2 font-medium text-white hover:bg-slate-800">
            Save Profile
          </button>
        </form>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <form onSubmit={changePassword} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-slate-900">Change Password</h2>
          <input type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} placeholder="Current Password" className="w-full rounded border border-slate-300 px-3 py-1.5" required />
          <input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="New Password (min 8 chars)" minLength={8} className="w-full rounded border border-slate-300 px-3 py-1.5" required />
          <button type="submit" className="rounded-lg bg-slate-900 px-4 py-2 font-medium text-white hover:bg-slate-800">
            Update Password
          </button>
        </form>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-slate-900">Principal Consent Ledger</h2>
          <form onSubmit={grantConsent} className="flex gap-2">
            <select value={consentPurpose} onChange={(e) => setConsentPurpose(e.target.value)} className="flex-1 rounded border border-slate-300 px-2.5 py-1.5">
              <option value="initiate_payments">initiate_payments</option>
              <option value="delegate_payment_authority">delegate_payment_authority</option>
              <option value="share_data_with_suppliers">share_data_with_suppliers</option>
              <option value="recurring_payments">recurring_payments</option>
            </select>
            <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800">
              Grant Consent
            </button>
          </form>
          <div className="divide-y divide-slate-100 max-h-48 overflow-y-auto">
            {consents.map((c) => (
              <div key={c.id} className="flex items-center justify-between py-2">
                <div>
                  <div className="font-mono font-medium">{c.purpose}</div>
                  <div className="text-[11px] text-slate-400">Evidence: {c.evidence_hash.slice(0, 14)}...</div>
                </div>
                {c.revoked_at ? (
                  <StatusBadge value="revoked" />
                ) : (
                  <button onClick={() => revokeConsent(c.id)} className="rounded border border-rose-300 bg-rose-50 px-2 py-0.5 text-rose-700 hover:bg-rose-100">
                    Revoke
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
