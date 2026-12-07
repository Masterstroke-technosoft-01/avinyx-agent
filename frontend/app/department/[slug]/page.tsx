"use client";

import React, { useEffect, use } from "react";
import { useRouter } from "next/navigation";
import DashboardLayout from "../../../components/DashboardLayout";
import DeptAdminDashboard from "../../../components/DeptAdminDashboard";
import { useApp } from "../../../context/AppContext";
import { DEPT_TO_SLUG, SLUG_TO_DEPT } from "../../../data/departments";

export default function DepartmentDynamicPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const router = useRouter();
  const unwrappedParams = use(params);
  const slug = unwrappedParams.slug;
  const targetDept = SLUG_TO_DEPT[slug] || "Roads & Infrastructure";

  const { currentUser, isAuthReady } = useApp();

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
      router.replace(`/department/${ownSlug}`);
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
      <DeptAdminDashboard department={targetDept} />
    </DashboardLayout>
  );
}
