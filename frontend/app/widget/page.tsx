"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ScanLine, FileText, Inbox, Sparkles, ShieldCheck } from "lucide-react";
import MediaOnlyUpload from "../../components/MediaOnlyUpload";
import ComplaintForm from "../../components/ComplaintForm";
import ComplaintsBoard from "../../components/ComplaintsBoard";

type WidgetTab = "scan" | "complaint" | "board";
const TAB_ORDER: Record<WidgetTab, number> = { scan: 0, complaint: 1, board: 2 };

export default function CivicWidgetPage() {
  return (
    <Suspense fallback={null}>
      <WidgetShell />
    </Suspense>
  );
}

function WidgetShell() {
  const params = useSearchParams();
  const initialTab = (params.get("tab") as WidgetTab) || "scan";
  const [tab, setTab] = useState<WidgetTab>(
    initialTab === "complaint" || initialTab === "board" ? initialTab : "scan"
  );
  const [turnDir, setTurnDir] = useState<"next" | "prev" | null>(null);
  const [turnCount, setTurnCount] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (typeof window === "undefined" || window.parent === window) return;
    const el = rootRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;

    const sendHeight = () => {
      const h = Math.ceil(el.scrollHeight);
      window.parent.postMessage({ type: "civic-widget:resize", height: h }, "*");
    };

    sendHeight();
    const ro = new ResizeObserver(sendHeight);
    ro.observe(el);
    return () => ro.disconnect();
  }, [tab]);

  const selectTab = (next: WidgetTab) => {
    if (next === tab) return;
    setTurnDir(TAB_ORDER[next] > TAB_ORDER[tab] ? "next" : "prev");
    setTurnCount((c) => c + 1);
    setTab(next);
  };

  const tabClass = (t: WidgetTab) =>
    `relative flex flex-1 items-center justify-center gap-1.5 px-2.5 py-2 text-xs font-semibold rounded-xl transition-all duration-200 cursor-pointer select-none ${
      tab === t
        ? "civic-3d-tab-active text-white"
        : "text-slate-600 hover:text-blue-700 hover:bg-white/60"
    }`;

  return (
    <div
      ref={rootRef}
      className="relative min-h-full w-full max-w-full overflow-x-hidden bg-gradient-to-br from-[#eef4ff] via-[#f8f9fa] to-[#e8efff] text-slate-900"
    >
      {/* Ambient 3D glass background orbs matching CivicCare blue theme */}
      <div
        aria-hidden="true"
        className="civic-orb pointer-events-none fixed -top-16 -left-16 h-56 w-56 rounded-full bg-blue-500/20 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="civic-orb pointer-events-none fixed -bottom-20 -right-14 h-64 w-64 rounded-full bg-indigo-500/20 blur-3xl"
        style={{ animationDelay: "-3.5s" }}
      />

      {/* Sticky Glassmorphic Header */}
      <header className="sticky top-0 z-30 px-3 pt-2.5 pb-2">
        <div className="civic-glass-panel relative overflow-hidden rounded-2xl px-3.5 py-2.5">
          <div className="civic-shimmer-line pointer-events-none absolute inset-0" />
          <div className="relative flex items-center justify-between gap-2.5">
            <div className="flex items-center gap-2.5 min-w-0">
              {/* 3D Floating Shield Badge */}
              <div className="civic-3d-badge flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 via-blue-700 to-indigo-700 text-white">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <h1 className="truncate text-sm font-bold tracking-tight text-slate-900">
                    CivicCare AI
                  </h1>
                  <span className="inline-flex items-center gap-0.5 rounded-full bg-blue-600/10 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700 border border-blue-500/20">
                    <Sparkles className="h-2.5 w-2.5" />
                    Live
                  </span>
                </div>
                <p className="truncate text-[11px] text-slate-500">
                  Instant hazard scan &amp; grievance routing
                </p>
              </div>
            </div>
          </div>

          {/* 3D Pill Tab Switcher */}
          <div
            role="tablist"
            className="relative mt-2.5 flex gap-1 rounded-xl bg-slate-200/55 p-1 backdrop-blur-md border border-white/60"
          >
            <button
              role="tab"
              aria-selected={tab === "scan"}
              onClick={() => selectTab("scan")}
              className={tabClass("scan")}
            >
              <ScanLine className="h-3.5 w-3.5 shrink-0" />
              <span>AI Scan</span>
            </button>
            <button
              role="tab"
              aria-selected={tab === "complaint"}
              onClick={() => selectTab("complaint")}
              className={tabClass("complaint")}
            >
              <FileText className="h-3.5 w-3.5 shrink-0" />
              <span>Report</span>
            </button>
            <button
              role="tab"
              aria-selected={tab === "board"}
              onClick={() => selectTab("board")}
              className={tabClass("board")}
            >
              <Inbox className="h-3.5 w-3.5 shrink-0" />
              <span>Status</span>
            </button>
          </div>
        </div>
      </header>

      {/* Glassmorphic Content Container with 3D Book Page-Turn Stage */}
      <main className="civic-book-stage relative z-10 px-3 pb-4">
        <div
          className={`civic-glass-panel civic-book-page rounded-2xl p-2.5 sm:p-3.5 ${
            turnDir === "next"
              ? turnCount % 2 === 0
                ? "civic-book-next-a"
                : "civic-book-next-b"
              : turnDir === "prev"
              ? turnCount % 2 === 0
                ? "civic-book-prev-a"
                : "civic-book-prev-b"
              : "civic-panel-enter"
          }`}
        >
          <div hidden={tab !== "scan"}>
            <MediaOnlyUpload />
          </div>
          <div hidden={tab !== "complaint"}>
            <ComplaintForm />
          </div>
          <div hidden={tab !== "board"}>
            <ComplaintsBoard active={tab === "board"} />
          </div>
        </div>
      </main>
    </div>
  );
}
