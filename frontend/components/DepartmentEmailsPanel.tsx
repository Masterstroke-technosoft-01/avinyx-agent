"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Mail, Plus, Send, Trash2, AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";

type DeptInfo = { name: string; handles: string };
type DeptEmail = { id: string; department_name: string; email: string; contact_name?: string | null; is_active: boolean };

const API = "/api/backend/department-emails";
const AUTH_NEEDED = "Please log in on the Super Admin login page to manage department emails.";

function authHeaders(json = false): HeadersInit {
  const token = typeof window !== "undefined" ? localStorage.getItem("civic_access_token") : null;
  return { ...(json ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) };
}

async function errorText(res: Response): Promise<string> {
  try {
    const j = await res.json();
    if (typeof j?.detail === "string") return j.detail;
    if (Array.isArray(j?.detail)) return j.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join("; ") || "Invalid input.";
    return j?.error?.message || `Request failed (${res.status}).`;
  } catch {
    return `Request failed (${res.status}).`;
  }
}

async function fetchAll(): Promise<{ departments: DeptInfo[]; emails: DeptEmail[] } | { error: string }> {
  try {
    const [d, e] = await Promise.all([
      fetch(`${API}/departments`, { headers: authHeaders(), cache: "no-store" }),
      fetch(API, { headers: authHeaders(), cache: "no-store" }),
    ]);
    if (d.status === 401 || d.status === 403) {
      return { error: AUTH_NEEDED };
    }
    if (!d.ok) return { error: await errorText(d) };
    if (!e.ok) return { error: await errorText(e) };
    return { departments: await d.json(), emails: await e.json() };
  } catch {
    return { error: "Could not reach the server to load department emails." };
  }
}

/** Super admin: register the department inboxes that receive case alert emails (not worker logins). */
export default function DepartmentEmailsPanel() {
  const [departments, setDepartments] = useState<DeptInfo[]>([]);
  const [emails, setEmails] = useState<DeptEmail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [dept, setDept] = useState("");
  const [email, setEmail] = useState("");
  const [contact, setContact] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  // fetch first, then set state in the promise callback (no synchronous setState inside the effect)
  const applyLoad = useCallback(() => {
    return fetchAll().then((r) => {
      if ("error" in r) {
        setError(r.error);
      } else {
        setError("");
        setDepartments(r.departments);
        setEmails(r.emails);
        setDept((cur) => cur || r.departments[0]?.name || "");
      }
      setLoading(false);
    });
  }, []);

  useEffect(() => {
    applyLoad();
  }, [applyLoad]);

  const load = () => {
    setLoading(true);
    applyLoad();
  };

  const byDept = useMemo(() => {
    const m: Record<string, DeptEmail[]> = {};
    emails.forEach((e) => (m[e.department_name] = [...(m[e.department_name] || []), e]));
    return m;
  }, [emails]);

  const register = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setError("");
    setNotice("");
    if (!dept || !email.trim()) {
      setError("Choose a department and enter an email address.");
      return;
    }
    setBusy("register");
    try {
      const res = await fetch(API, {
        method: "POST",
        headers: authHeaders(true),
        body: JSON.stringify({ department_name: dept, email: email.trim(), contact_name: contact.trim() || null }),
      });
      if (!res.ok) throw new Error(await errorText(res));
      const row: DeptEmail = await res.json();
      setEmails((cur) => [...cur, row]);
      setNotice(`${row.email} will now receive case alerts for ${row.department_name}.`);
      setEmail("");
      setContact("");
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Could not register the email.");
    } finally {
      setBusy(null);
    }
  };

  const toggle = async (row: DeptEmail) => {
    setBusy(row.id);
    setError("");
    try {
      const res = await fetch(`${API}/${row.id}`, {
        method: "PATCH",
        headers: authHeaders(true),
        body: JSON.stringify({ is_active: !row.is_active }),
      });
      if (!res.ok) throw new Error(await errorText(res));
      const upd: DeptEmail = await res.json();
      setEmails((cur) => cur.map((e) => (e.id === upd.id ? upd : e)));
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Could not update the email.");
    } finally {
      setBusy(null);
    }
  };

  const remove = async (row: DeptEmail) => {
    if (!window.confirm(`Remove ${row.email} from ${row.department_name}? It will stop receiving case alerts.`)) return;
    setBusy(row.id);
    setError("");
    try {
      const res = await fetch(`${API}/${row.id}`, { method: "DELETE", headers: authHeaders() });
      if (!res.ok && res.status !== 204) throw new Error(await errorText(res));
      setEmails((cur) => cur.filter((e) => e.id !== row.id));
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Could not remove the email.");
    } finally {
      setBusy(null);
    }
  };

  const sendTest = async (row: DeptEmail) => {
    setBusy(row.id);
    setError("");
    setNotice("");
    try {
      const res = await fetch(`${API}/${row.id}/test`, { method: "POST", headers: authHeaders() });
      if (!res.ok) throw new Error(await errorText(res));
      setNotice(`Test email sent to ${row.email}. Ask them to check their inbox (and spam folder).`);
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Could not send the test email.");
    } finally {
      setBusy(null);
    }
  };

  if (!loading && error === AUTH_NEEDED) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-4 max-w-3xl">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <Mail className="w-4 h-4 text-blue-600" /> Department Notification Emails
        </h2>
        <p className="text-xs text-slate-500 mt-1">{AUTH_NEEDED}</p>
        <a href="/login/superadmin"
          className="inline-block mt-3 rounded-md bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold px-3 py-2">
          Go to Super Admin login
        </a>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="bg-white border border-slate-200 rounded-xl p-4">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <Mail className="w-4 h-4 text-blue-600" /> Department Notification Emails
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          Register the email address of each department. When the AI confirms a hazard (any severity), the case
          details, location and photo are emailed to the active addresses of the assigned department.
        </p>

        <form onSubmit={register} className="mt-3 grid grid-cols-1 md:grid-cols-4 gap-2 items-end">
          <label className="text-xs text-slate-600">
            Department
            <select value={dept} onChange={(e) => setDept(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm bg-white">
              {departments.map((d) => (
                <option key={d.name} value={d.name}>{d.name}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            Department email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="roads@city.gov.in"
              className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm" />
          </label>
          <label className="text-xs text-slate-600">
            Contact name (optional)
            <input value={contact} onChange={(e) => setContact(e.target.value)} placeholder="Executive Engineer"
              className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm" />
          </label>
          <button type="submit" disabled={busy === "register" || !departments.length}
            className="rounded-md bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white text-sm font-semibold px-3 py-2 flex items-center justify-center gap-1.5">
            <Plus className="w-4 h-4" /> {busy === "register" ? "Registering..." : "Register Email"}
          </button>
        </form>

        {error && (
          <div className="mt-3 p-2.5 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" /> {error}
          </div>
        )}
        {notice && (
          <div className="mt-3 p-2.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" /> {notice}
          </div>
        )}
      </div>

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-100">
          <span className="text-xs font-semibold text-slate-700">Registered addresses by department</span>
          <button type="button" onClick={load} className="text-xs text-blue-600 hover:underline flex items-center gap-1">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
        {loading ? (
          <p className="p-4 text-xs text-slate-500">Loading...</p>
        ) : (
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-slate-500 bg-slate-50 border-b border-slate-100">
                <th className="px-4 py-2">Department</th>
                <th className="px-4 py-2">Handles</th>
                <th className="px-4 py-2">Email</th>
                <th className="px-4 py-2">Contact</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {departments.map((d) => {
                const rows = byDept[d.name] || [];
                if (!rows.length) {
                  return (
                    <tr key={d.name} className="border-b border-slate-100">
                      <td className="px-4 py-2 font-semibold text-slate-800">{d.name}</td>
                      <td className="px-4 py-2 text-slate-500">{d.handles}</td>
                      <td className="px-4 py-2 text-amber-700" colSpan={4}>No email registered: this department gets no case alerts.</td>
                    </tr>
                  );
                }
                return rows.map((r, i) => (
                  <tr key={r.id} className="border-b border-slate-100">
                    <td className="px-4 py-2 font-semibold text-slate-800">{i === 0 ? d.name : ""}</td>
                    <td className="px-4 py-2 text-slate-500">{i === 0 ? d.handles : ""}</td>
                    <td className="px-4 py-2 font-mono text-slate-800 break-all">{r.email}</td>
                    <td className="px-4 py-2 text-slate-600">{r.contact_name || "-"}</td>
                    <td className="px-4 py-2">
                      <button type="button" onClick={() => toggle(r)} disabled={busy === r.id}
                        className={`px-2 py-0.5 rounded border font-semibold ${r.is_active
                          ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                          : "bg-slate-50 text-slate-500 border-slate-200"}`}
                        title="Click to turn alerts on/off">
                        {r.is_active ? "Active" : "Paused"}
                      </button>
                    </td>
                    <td className="px-4 py-2">
                      <div className="flex justify-end gap-2">
                        <button type="button" onClick={() => sendTest(r)} disabled={busy === r.id}
                          className="px-2 py-1 rounded border border-blue-200 text-blue-700 hover:bg-blue-50 flex items-center gap-1">
                          <Send className="w-3.5 h-3.5" /> Send test
                        </button>
                        <button type="button" onClick={() => remove(r)} disabled={busy === r.id}
                          className="px-2 py-1 rounded border border-rose-200 text-rose-700 hover:bg-rose-50 flex items-center gap-1">
                          <Trash2 className="w-3.5 h-3.5" /> Remove
                        </button>
                      </div>
                    </td>
                  </tr>
                ));
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
