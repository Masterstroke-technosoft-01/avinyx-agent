"use client";

/*
 * SINGLE-PAGE MODE: the app opens directly on the AI Vision upload scanner.
 * All other routes are redirected to "/" by proxy.ts.
 * To restore the full multi-page app: delete proxy.ts and uncomment the original page below.
 */
import React, { useState } from "react";
import { ScanLine, FileText, Inbox } from "lucide-react";
import MediaOnlyUpload from "../components/MediaOnlyUpload";
import ComplaintForm from "../components/ComplaintForm";
import ComplaintsBoard from "../components/ComplaintsBoard";

type Tab = "scan" | "complaint" | "board";

export default function RootHomePage() {
  const [tab, setTab] = useState<Tab>("scan");

  const tabClass = (t: Tab) =>
    `flex items-center gap-2 px-4 py-2 text-sm font-semibold rounded-md transition ${
      tab === t ? "bg-white text-blue-700 shadow-sm border border-slate-200" : "text-slate-600 hover:text-slate-900"
    }`;

  return (
    <main className="min-h-screen w-full px-4 py-5 sm:px-6 lg:px-7 bg-[#F8F9FA]">
      <div role="tablist" className="inline-flex gap-1 p-1 mb-5 bg-slate-100 border border-slate-200 rounded-lg">
        <button role="tab" aria-selected={tab === "scan"} onClick={() => setTab("scan")} className={tabClass("scan")}>
          <ScanLine className="w-4 h-4" />
          AI Photo Scan
        </button>
        <button role="tab" aria-selected={tab === "complaint"} onClick={() => setTab("complaint")} className={tabClass("complaint")}>
          <FileText className="w-4 h-4" />
          File a Complaint
        </button>
        <button role="tab" aria-selected={tab === "board"} onClick={() => setTab("board")} className={tabClass("board")}>
          <Inbox className="w-4 h-4" />
          Complaints &amp; Departments
        </button>
      </div>

      {/* Both stay mounted so switching tabs doesn't lose an in-progress upload or form */}
      <div hidden={tab !== "scan"}>
        <MediaOnlyUpload />
      </div>
      <div hidden={tab !== "complaint"}>
        <ComplaintForm />
      </div>
      <div hidden={tab !== "board"}>
        <ComplaintsBoard active={tab === "board"} />
      </div>
    </main>
  );
}

/* ---------------- ORIGINAL PAGE (commented out) ----------------
import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import DashboardLayout from "../components/DashboardLayout";
import SuperAdminDashboard from "../components/SuperAdminDashboard";
import CitizenDashboard from "../components/CitizenDashboard";
import { useApp } from "../context/AppContext";
import { DEPT_TO_SLUG } from "../data/departments";

export default function RootHomePage() {
  const router = useRouter();
  const { currentUser, isAuthReady } = useApp();

  useEffect(() => {
    if (!isAuthReady) return;
    if (!currentUser) {
      router.replace("/login");
      return;
    }
    if (currentUser.role === "dept_admin") {
      const slug = DEPT_TO_SLUG[currentUser.department || "Roads & Infrastructure"] || "roads-infrastructure";
      router.replace(`/department/${slug}`);
    }
  }, [currentUser, isAuthReady, router]);

  if (!isAuthReady || !currentUser || currentUser.role === "dept_admin") {
    return null;
  }

  return (
    <DashboardLayout>
      {currentUser.role === "super_admin" && <SuperAdminDashboard />}
      {currentUser.role === "citizen" && <CitizenDashboard />}
    </DashboardLayout>
  );
}
---------------------------------------------------------------- */
