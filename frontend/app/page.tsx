"use client";

/*
 * SINGLE-PAGE MODE: the app opens directly on the AI Vision upload scanner.
 * All other routes are redirected to "/" by proxy.ts.
 * To restore the full multi-page app: delete proxy.ts and uncomment the original page below.
 */
import React, { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ScanLine, FileText, Inbox, Mail } from "lucide-react";
import MediaOnlyUpload from "../components/MediaOnlyUpload";
import ComplaintForm from "../components/ComplaintForm";
import ComplaintsBoard from "../components/ComplaintsBoard";
import DepartmentEmailsPanel from "../components/DepartmentEmailsPanel";

type Tab = "scan" | "complaint" | "board" | "emails";

// useSearchParams needs a Suspense boundary in a prerendered page
export default function RootHomePage() {
  return (
    <Suspense fallback={null}>
      <HomeTabs />
    </Suspense>
  );
}

function HomeTabs() {
  // "/?tab=emails" opens Department Emails directly (used after super admin login)
  const params = useSearchParams();
  const [tab, setTab] = useState<Tab>(params.get("tab") === "emails" ? "emails" : "scan");

  const tabClass = (t: Tab) =>
    `flex flex-1 md:flex-none items-center justify-center md:justify-start gap-1.5 md:gap-2 px-2 md:px-4 py-2 text-xs md:text-sm font-semibold whitespace-nowrap rounded-md transition ${
      tab === t ? "bg-white text-blue-700 shadow-sm border border-slate-200" : "text-slate-600 hover:text-slate-900"
    }`;

  return (
    <main className="min-h-screen w-full px-3 py-3 sm:px-6 sm:py-5 lg:px-7 bg-[#F8F9FA]">
      <div role="tablist" className="flex w-full md:inline-flex md:w-auto gap-1 p-1 mb-4 md:mb-5 bg-slate-100 border border-slate-200 rounded-lg">
        <button role="tab" aria-selected={tab === "scan"} onClick={() => setTab("scan")} className={tabClass("scan")}>
          <ScanLine className="w-4 h-4" />
          <span className="md:hidden">AI Scan</span>
          <span className="hidden md:inline">AI Photo Scan</span>
        </button>
        <button role="tab" aria-selected={tab === "complaint"} onClick={() => setTab("complaint")} className={tabClass("complaint")}>
          <FileText className="w-4 h-4" />
          <span className="md:hidden">Complaint</span>
          <span className="hidden md:inline">File a Complaint</span>
        </button>
        <button role="tab" aria-selected={tab === "board"} onClick={() => setTab("board")} className={tabClass("board")}>
          <Inbox className="w-4 h-4" />
          <span className="md:hidden">Status</span>
          <span className="hidden md:inline">Complaints &amp; Departments</span>
        </button>
        <button role="tab" aria-selected={tab === "emails"} onClick={() => setTab("emails")} className={tabClass("emails")}>
          <Mail className="w-4 h-4" />
          <span className="md:hidden">Emails</span>
          <span className="hidden md:inline">Department Emails</span>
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
      {tab === "emails" && <DepartmentEmailsPanel />}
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
