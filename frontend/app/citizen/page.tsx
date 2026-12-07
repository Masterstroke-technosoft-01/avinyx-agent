"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import DashboardLayout from "../../components/DashboardLayout";
import CitizenDashboard from "../../components/CitizenDashboard";
import { useApp } from "../../context/AppContext";
import { DEPT_TO_SLUG } from "../../data/departments";

export default function CitizenPage() {
  const router = useRouter();
  const { currentUser, isAuthReady, setActiveView } = useApp();

  useEffect(() => {
    if (!isAuthReady) return;
    if (!currentUser) {
      router.replace("/login/citizen");
      return;
    }
    if (currentUser.role === "dept_admin") {
      const slug = DEPT_TO_SLUG[currentUser.department || "Roads & Infrastructure"] || "roads-infrastructure";
      router.replace(`/department/${slug}`);
      return;
    }
    setActiveView("dashboard");
  }, [currentUser, isAuthReady, setActiveView, router]);

  if (!isAuthReady || !currentUser || currentUser.role === "dept_admin") {
    return null;
  }

  return (
    <DashboardLayout>
      <CitizenDashboard />
    </DashboardLayout>
  );
}
