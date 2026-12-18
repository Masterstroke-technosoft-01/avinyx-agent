"use client";

/*
 * SINGLE-PAGE MODE: the app opens directly on the AI Vision upload scanner.
 * All other routes are redirected to "/" by proxy.ts.
 * To restore the full multi-page app: delete proxy.ts and uncomment the original page below.
 */
import React, { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import MediaOnlyUpload from "../components/MediaOnlyUpload";
import ComplaintForm from "../components/ComplaintForm";
import ComplaintsBoard from "../components/ComplaintsBoard";
import DepartmentEmailsPanel from "../components/DepartmentEmailsPanel";
import TopNav, { type Tab } from "../components/TopNav";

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

  return (
    <div className="min-h-screen bg-[#F6F9FD]">
      <TopNav
        tab={tab}
        onTab={(t) => {
          setTab(t);
          window.scrollTo({ top: 0 });
        }}
      />
      <main className="max-w-[1520px] mx-auto px-4 sm:px-6 xl:px-8 py-5 xl:py-7">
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
    </div>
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
