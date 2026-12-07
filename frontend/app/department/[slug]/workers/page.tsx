"use client";

import React, { useEffect, use } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Building2, Users } from "lucide-react";
import DashboardLayout from "../../../../components/DashboardLayout";
import WorkerRegistrationPanel from "../../../../components/WorkerRegistrationPanel";
import { useApp } from "../../../../context/AppContext";
import { DEPT_TO_SLUG, SLUG_TO_DEPT } from "../../../../data/departments";

export default function DepartmentWorkersPortalPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const router = useRouter();
  const unwrappedParams = use(params);
  const slug = unwrappedParams.slug;
  const targetDept = SLUG_TO_DEPT[slug] || "Roads & Infrastructure";
  const canonicalSlug = DEPT_TO_SLUG[targetDept];

  const { currentUser, isAuthReady, departments } = useApp();

  useEffect(() => {
    if (!isAuthReady) return;
    if (!currentUser) {
      router.replace(`/login/department?dept=${slug}`);
      return;
    }
    if (currentUser.role === "citizen") {
      router.replace("/citizen");
      return;
    }
    if (currentUser.role === "dept_admin" && currentUser.department && currentUser.department !== targetDept) {
      const ownSlug = DEPT_TO_SLUG[currentUser.department] || "roads-infrastructure";
      router.replace(`/department/${ownSlug}/workers`);
    }
  }, [currentUser, isAuthReady, targetDept, router]);

  const isAuthorized =
    isAuthReady &&
    (currentUser?.role === "super_admin" ||
      (currentUser?.role === "dept_admin" && currentUser?.department === targetDept));

  if (!isAuthorized) {
    return null;
  }

  return (
    <DashboardLayout>
      <div className="space-y-4">
        {/* Header Bar */}
        <div className="bg-white border border-slate-200 rounded-lg px-5 py-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Link
                href={`/department/${canonicalSlug}`}
                className="inline-flex items-center gap-1 font-medium text-blue-600 hover:text-blue-700"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Back to {targetDept} Console</span>
              </Link>
              <span>/</span>
              <span>Worker Registration Portal</span>
            </div>
            <h1 className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <Users className="w-5 h-5 text-blue-600" />
              <span>{targetDept} — Worker Registration Portal</span>
            </h1>
            <p className="text-xs text-slate-500">
              Dedicated onboarding portal for {targetDept} field engineers, inspectors, and response staff.
            </p>
          </div>

          {/* Quick Department Switcher (Super Admin only) */}
          {currentUser?.role === "super_admin" && (
            <div className="flex flex-wrap items-center gap-1.5">
              {departments.map((dept) => {
                const deptSlug = DEPT_TO_SLUG[dept];
                const isCurrent = dept === targetDept;
                return (
                  <Link
                    key={dept}
                    href={`/department/${deptSlug}/workers`}
                    className={`px-2.5 py-1 rounded text-[11px] font-medium border transition inline-flex items-center gap-1 ${
                      isCurrent
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    <Building2 className="w-3 h-3" />
                    <span>{dept}</span>
                  </Link>
                );
              })}
            </div>
          )}
        </div>

        <WorkerRegistrationPanel department={targetDept} />
      </div>
    </DashboardLayout>
  );
}
