"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import DashboardLayout from "../../components/DashboardLayout";
import SuperAdminDashboard from "../../components/SuperAdminDashboard";
import { useApp } from "../../context/AppContext";
import { DEPT_TO_SLUG } from "../../data/departments";

export default function SuperAdminPage() {
  const router = useRouter();
  const { currentUser, isAuthReady } = useApp();

  useEffect(() => {
    if (!isAuthReady) return;
    if (!currentUser) {
      router.replace("/login/superadmin");
      return;
    }
    if (currentUser.role === "dept_admin") {
      const slug = DEPT_TO_SLUG[currentUser.department || "Roads & Infrastructure"] || "roads-infrastructure";
      router.replace(`/department/${slug}`);
      return;
    }
    if (currentUser.role !== "super_admin") {
      router.replace("/citizen");
    }
  }, [currentUser, isAuthReady, router]);

  if (!isAuthReady || currentUser?.role !== "super_admin") {
    return null;
  }

  return (
    <DashboardLayout>
      <SuperAdminDashboard />
    </DashboardLayout>
  );
}
