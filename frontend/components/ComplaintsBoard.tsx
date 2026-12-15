"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Building2, RefreshCw, Search, Inbox, MapPin, Clock, AlertTriangle, ImageIcon } from "lucide-react";
import {
  CASE_SYNCED_EVENT,
  canUseLocalhostFallback,
  loadCachedPublicFeed,
  saveCachedPublicFeed,
} from "../lib/offlineQueue";
import BlockchainVerify from "./BlockchainVerify";

type Attachment = { id: string; file_url: string; media_type: string };
type CaseRow = {
  id: string;
  title: string;
  description: string;
  ward?: string | null;
  status: string;
  ai_severity?: number | null;
  ai_intent?: string | null;
  assigned_department?: string | null;
  created_at: string;
  attachments?: Attachment[];
  blockchain_tx?: string | null;
};

const ALL = "All";

const sevLabel = (s?: number | null) =>
  s == null ? "—" : s >= 9 ? "Critical" : s >= 7 ? "High" : s >= 4 ? "Medium" : "Low";
const sevStyle = (s?: number | null) =>
  s == null
    ? "bg-slate-100 text-slate-600 border-slate-200"
    : s >= 9
    ? "bg-red-50 text-red-700 border-red-200"
    : s >= 7
    ? "bg-orange-50 text-orange-700 border-orange-200"
    : s >= 4
    ? "bg-amber-50 text-amber-700 border-amber-200"
    : "bg-emerald-50 text-emerald-700 border-emerald-200";

const pretty = (v?: string | null) =>
  (v || "unknown").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

const statusStyle = (s: string) =>
  s === "closed" || s === "resolved"
    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
    : s === "in_progress"
    ? "bg-blue-50 text-blue-700 border-blue-200"
    : s === "duplicate"
    ? "bg-slate-100 text-slate-600 border-slate-200"
    : "bg-amber-50 text-amber-700 border-amber-200";

const mediaUrl = (u: string) => (/^https?:\/\//.test(u) ? u : `/${u.replace(/^\.?\/*/, "")}`);

const timeAgo = (iso: string) => {
  const t = new Date(iso.endsWith("Z") ? iso : `${iso}Z`).getTime();
  const m = Math.max(0, Math.round((Date.now() - t) / 60000));
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.round(h / 24)} d ago`;
};

export default function ComplaintsBoard({ active = true }: { active?: boolean }) {
  const [cases, setCases] = useState<CaseRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dept, setDept] = useState<string>(ALL);
  const [status, setStatus] = useState<string>(ALL);
  const [query, setQuery] = useState("");
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      let res: Response | null = null;
      try {
        const r = await fetch("/api/backend/cases/feed/public", { cache: "no-store" });
        if (r.ok || r.status < 500) res = r;
      } catch {
        // Proxy unreachable
      }
      if (!res && canUseLocalhostFallback()) {
        res = await fetch("http://localhost:8001/api/v1/cases/feed/public", { cache: "no-store" });
      }
      if (!res) throw new Error("Backend server is unreachable.");
      if (!res.ok) throw new Error(`Server error (${res.status})`);
      const rows = await res.json();
      setCases(rows);
      setUpdatedAt(new Date());
      saveCachedPublicFeed(rows);
    } catch (e) {
      const cached = loadCachedPublicFeed<CaseRow>();
      if (cached && cached.rows.length > 0) {
        setCases(cached.rows);
        setUpdatedAt(new Date(cached.updatedAt));
        setError(null);
      } else {
        setError(e instanceof Error ? e.message : "Could not load complaints. Is the backend running?");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  // Load when the tab becomes visible, then refresh every 20 s while it stays open
  useEffect(() => {
    if (!active) return;
    const init = setTimeout(() => {
      void load();
    }, 0);
    const t = setInterval(() => {
      void load();
    }, 20000);
    const onSynced = () => {
      void load();
    };
    window.addEventListener(CASE_SYNCED_EVENT, onSynced);
    return () => {
      clearTimeout(init);
      clearInterval(t);
      window.removeEventListener(CASE_SYNCED_EVENT, onSynced);
    };
  }, [active, load]);

  const byDept = useMemo(() => {
    const m = new Map<string, number>();
    for (const c of cases) {
      const d = c.assigned_department || "Unassigned";
      m.set(d, (m.get(d) || 0) + 1);
    }
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [cases]);

  const statuses = useMemo(() => [ALL, ...Array.from(new Set(cases.map((c) => c.status)))], [cases]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cases.filter(
      (c) =>
        (dept === ALL || (c.assigned_department || "Unassigned") === dept) &&
        (status === ALL || c.status === status) &&
        (!q ||
          c.title.toLowerCase().includes(q) ||
          (c.ward || "").toLowerCase().includes(q) ||
          (c.ai_intent || "").toLowerCase().includes(q) ||
          c.id.toLowerCase().startsWith(q))
    );
  }, [cases, dept, status, query]);

  return (
    <div className="space-y-4 md:space-y-5">
      {/* Header */}
      <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-5 shadow-2xs flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Inbox className="w-5 h-5 text-blue-600" />
            Complaints &amp; Department Assignment
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">
            Latest {cases.length} complaints and the department each one was routed to.
            {updatedAt && <span className="text-slate-400"> · updated {updatedAt.toLocaleTimeString()}</span>}
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-3 py-1.5 rounded disabled:opacity-60"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Department summary (click to filter) */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2 md:gap-3">
        <button
          onClick={() => setDept(ALL)}
          className={`text-left bg-white border rounded-lg p-3 shadow-2xs transition ${dept === ALL ? "border-blue-500 ring-1 ring-blue-500" : "border-slate-200 hover:border-slate-300"}`}
        >
          <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono">All departments</div>
          <div className="text-2xl font-bold text-slate-900">{cases.length}</div>
        </button>
        {byDept.map(([d, n]) => (
          <button
            key={d}
            onClick={() => setDept(d === dept ? ALL : d)}
            className={`text-left bg-white border rounded-lg p-3 shadow-2xs transition ${dept === d ? "border-blue-500 ring-1 ring-blue-500" : "border-slate-200 hover:border-slate-300"}`}
          >
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono truncate flex items-center gap-1">
              <Building2 className="w-3 h-3 shrink-0" />
              {d}
            </div>
            <div className="text-2xl font-bold text-slate-900">{n}</div>
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search title, ward, issue or ticket ID"
            className="w-full pl-8 pr-3 py-2 text-base md:text-sm rounded border border-slate-300 bg-white focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="flex-1 md:flex-none px-3 py-2 text-base md:text-sm rounded border border-slate-300 bg-white"
          aria-label="Filter by status"
        >
          {statuses.map((s) => (
            <option key={s} value={s}>
              {s === ALL ? "All statuses" : pretty(s)}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="flex items-start gap-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded p-3">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Complaint list */}
      <div className="bg-white border border-slate-200 rounded-lg shadow-2xs overflow-hidden">
        <div className="hidden md:grid grid-cols-[64px_1fr_190px_110px_120px_110px_190px] gap-3 px-4 py-2 bg-slate-50 border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-500 font-mono">
          <span />
          <span>Complaint</span>
          <span>Assigned department</span>
          <span>Severity</span>
          <span>Status</span>
          <span>Filed</span>
          <span>Blockchain</span>
        </div>

        {filtered.length === 0 && !loading && (
          <div className="p-10 text-center text-sm text-slate-500">No complaints match these filters.</div>
        )}

        {filtered.map((c) => {
          const img = c.attachments?.find((a) => a.media_type?.startsWith("image") || /\.(jpe?g|png|webp)$/i.test(a.file_url));
          return (
            <div
              key={c.id}
              className="grid grid-cols-[64px_1fr] md:grid-cols-[64px_1fr_190px_110px_120px_110px_190px] gap-3 px-3 md:px-4 py-3 border-b border-slate-100 last:border-0 items-center hover:bg-slate-50/60"
            >
              <div className="w-16 h-12 rounded bg-slate-100 overflow-hidden flex items-center justify-center">
                {img ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={mediaUrl(img.file_url)} alt="" className="w-full h-full object-cover" loading="lazy" />
                ) : (
                  <ImageIcon className="w-5 h-5 text-slate-300" />
                )}
              </div>

              <div className="min-w-0">
                <div className="text-sm font-semibold text-slate-900 truncate" title={c.title}>
                  {c.title}
                </div>
                <div className="text-[11px] text-slate-500 flex flex-wrap gap-x-3 gap-y-0.5 mt-0.5">
                  <span className="font-mono">#{c.id.slice(0, 8).toUpperCase()}</span>
                  <span>{pretty(c.ai_intent)}</span>
                  {c.ward && (
                    <span className="inline-flex items-center gap-0.5">
                      <MapPin className="w-3 h-3" />
                      {c.ward}
                    </span>
                  )}
                </div>
                {/* compact meta for mobile */}
                <div className="md:hidden flex flex-wrap gap-1.5 mt-1.5">
                  <span className="text-[11px] font-semibold text-blue-700">{c.assigned_department || "Unassigned"}</span>
                  <span className={`text-[10px] px-1.5 rounded border ${sevStyle(c.ai_severity)}`}>{sevLabel(c.ai_severity)}</span>
                  <span className={`text-[10px] px-1.5 rounded border ${statusStyle(c.status)}`}>{pretty(c.status)}</span>
                </div>
              </div>

              <div className="hidden md:flex items-center gap-1.5 text-sm text-slate-800 min-w-0">
                <Building2 className="w-4 h-4 text-blue-600 shrink-0" />
                <span className="truncate">{c.assigned_department || "Unassigned"}</span>
              </div>
              <div className="hidden md:block">
                <span className={`text-xs font-semibold px-2 py-0.5 rounded border ${sevStyle(c.ai_severity)}`}>
                  {sevLabel(c.ai_severity)}
                  {c.ai_severity != null ? ` ${c.ai_severity}` : ""}
                </span>
              </div>
              <div className="hidden md:block">
                <span className={`text-xs px-2 py-0.5 rounded border ${statusStyle(c.status)}`}>{pretty(c.status)}</span>
              </div>
              <div className="hidden md:flex items-center gap-1 text-xs text-slate-500">
                <Clock className="w-3.5 h-3.5" />
                {timeAgo(c.created_at)}
              </div>
              <div className="col-start-2 md:col-start-auto min-w-0">
                <BlockchainVerify caseId={c.id} recorded={Boolean(c.blockchain_tx)} />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
