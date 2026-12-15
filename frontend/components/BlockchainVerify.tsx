"use client";

import React, { useState } from "react";
import { AlertTriangle, Clock, ExternalLink, Loader2, ShieldCheck } from "lucide-react";

type Difference = { field: string; on_chain: unknown; database: unknown };
type Result = {
  state: "not_recorded" | "pending" | "verified" | "changed";
  explorer_url?: string | null;
  differences: Difference[];
};

const show = (v: unknown) => (Array.isArray(v) ? v.join(", ") : String(v ?? "—"));

/** Opens the case's transaction in the blockchain explorer, recording the case first if needed, and compares it with the database. */
export default function BlockchainVerify({
  caseId,
  recorded = false,
  skipConfirm = false,
  large = false,
}: {
  caseId: string;
  recorded?: boolean;
  /** For a case that was just analysed: the backend is already recording it, so there is nothing to confirm */
  skipConfirm?: boolean;
  large?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onChain = recorded || (result !== null && result.state !== "not_recorded");

  const verify = async () => {
    if (
      !onChain &&
      !skipConfirm &&
      !window.confirm(
        "Verify this case and record it on the blockchain?\n\nIts issue type, department, severity, ward and AI labels become public and can't be changed or deleted."
      )
    ) {
      return;
    }
    // Opened during the click: browsers block new tabs that are opened after a network request
    const tab = window.open("", "_blank");
    if (tab) {
      tab.opener = null;
      tab.document.title = "Opening transaction";
      tab.document.body.textContent = "Opening the blockchain transaction…";
    }
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`/api/backend/cases/${caseId}/blockchain`, { method: "POST" });
      const body = await res.json().catch(() => null);
      if (!res.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `Server error (${res.status})`);
      setResult(body);
      if (body.explorer_url) tab?.location.replace(body.explorer_url);
      else tab?.close();
    } catch (e) {
      tab?.close();
      setResult(null);
      setError(e instanceof Error ? e.message : "Verification failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-1" aria-live="polite">
      <button
        type="button"
        onClick={verify}
        disabled={busy}
        className={`inline-flex items-center justify-center gap-1.5 whitespace-nowrap text-xs text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-3 transition disabled:opacity-60 ${
          large ? "w-full py-2 rounded-md font-semibold" : "py-1.5 rounded font-medium"
        }`}
      >
        {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
        {busy ? "Verifying…" : "Verify with Blockchain"}
      </button>

      {!result && !error && recorded && <div className="text-[11px] text-slate-500">Sent to blockchain</div>}

      {result?.state === "verified" && (
        <div className="flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
          <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
          Verified
        </div>
      )}
      {result?.state === "pending" && (
        <div className="flex items-center gap-1 text-[11px] text-amber-700">
          <Clock className="w-3.5 h-3.5 shrink-0" />
          Waiting for confirmation
        </div>
      )}
      {result?.state === "changed" && (
        <div className="text-[11px] text-red-700">
          <div className="flex items-center gap-1 font-semibold">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
            Changed since recorded
          </div>
          {result.differences.map((d) => (
            <div key={d.field} className="break-words">
              {d.field.replace(/_/g, " ")}: {show(d.on_chain)} → {show(d.database)}
            </div>
          ))}
        </div>
      )}
      {result?.explorer_url && (
        <a
          href={result.explorer_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-[11px] text-blue-700 hover:underline"
        >
          Transaction
          <ExternalLink className="w-3 h-3" />
        </a>
      )}
      {error && <div className="text-[11px] text-red-700 break-words">{error}</div>}
    </div>
  );
}
