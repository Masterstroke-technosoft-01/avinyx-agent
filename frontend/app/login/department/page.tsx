"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Building2,
  Mail,
  Lock,
  Eye,
  EyeOff,
  ArrowRight,
  CheckCircle2,
  AlertTriangle
} from "lucide-react";
import { useApp } from "../../../context/AppContext";
import { DEPT_ADMIN_EMAIL, DEPT_TO_SLUG, SLUG_TO_DEPT } from "../../../data/departments";
import { Department } from "../../../types";

export default function DepartmentLoginPage() {
  const router = useRouter();
  const { authenticateUser, departments } = useApp();

  const [selectedDept, setSelectedDept] = useState<Department>("Roads & Infrastructure");
  const [email, setEmail] = useState(DEPT_ADMIN_EMAIL["Roads & Infrastructure"]);
  const [password, setPassword] = useState("admin123");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const deptParam = new URLSearchParams(window.location.search).get("dept");
    if (deptParam && SLUG_TO_DEPT[deptParam]) {
      const target = SLUG_TO_DEPT[deptParam];
      setSelectedDept(target);
      setEmail(DEPT_ADMIN_EMAIL[target] || "dept.roads@civic.gov");
    }
  }, []);

  const handleDeptChange = (dept: Department) => {
    setSelectedDept(dept);
    setEmail(DEPT_ADMIN_EMAIL[dept] || "dept.roads@civic.gov");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    setIsSubmitting(true);

    const res = await authenticateUser(email, password, "dept_admin");
    setIsSubmitting(false);

    if (res.ok && res.user) {
      const assignedDept = res.user.department || selectedDept;
      setSuccessMsg(`Authenticated for ${assignedDept}. Redirecting to your department queue...`);
      const slug = DEPT_TO_SLUG[assignedDept] || "roads-infrastructure";
      setTimeout(() => router.push(`/department/${slug}`), 500);
    } else {
      setErrorMsg(res.error || "Invalid department credentials. Please verify your email and password.");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col justify-center items-center px-4 py-12">
      <div className="w-full max-w-md bg-white rounded-3xl p-8 border border-slate-200 shadow-xl space-y-6">
        {/* Header */}
        <div className="text-center space-y-1">
          <div className="w-12 h-12 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto mb-3">
            <Building2 className="w-6 h-6" />
          </div>
          <h2 className="text-2xl font-black text-slate-900">Department Administration</h2>
          <p className="text-xs text-slate-500">
            Authorized municipal officers & dispatch supervisor login portal.
          </p>
        </div>

        {/* Alerts */}
        {errorMsg && (
          <div className="p-3 bg-rose-50 text-rose-700 text-xs rounded-xl flex items-center gap-2 border border-rose-200">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
        {successMsg && (
          <div className="p-3 bg-emerald-50 text-emerald-700 text-xs rounded-xl flex items-center gap-2 border border-emerald-200">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">
              Select Your Department *
            </label>
            <select
              value={selectedDept}
              onChange={(e) => handleDeptChange(e.target.value as Department)}
              className="w-full px-3.5 py-2.5 text-xs rounded-xl border border-slate-300 focus:border-emerald-500 bg-white font-medium"
            >
              {departments.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">Official Municipal Email *</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="officer@civic.gov"
                className="w-full pl-10 pr-3.5 py-2.5 text-xs rounded-xl border border-slate-300 focus:border-emerald-500 outline-none font-mono"
                required
              />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="text-xs font-bold text-slate-700">Password *</label>
              <Link
                href="/login/forgot-password"
                className="text-[11px] font-semibold text-emerald-600 hover:text-emerald-700"
              >
                Forgot Password?
              </Link>
            </div>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full pl-10 pr-10 py-2.5 text-xs rounded-xl border border-slate-300 focus:border-emerald-500 outline-none"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-3 text-slate-400 hover:text-slate-600"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full py-2.5 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow-md shadow-emerald-600/20"
          >
            <span>{isSubmitting ? "Verifying Credentials..." : `Login to ${selectedDept} Portal`}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </form>

        <div className="pt-2 text-center border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <Link href="/login" className="hover:text-slate-800">
            ← Role Selector
          </Link>
          <span className="text-[11px] text-slate-400">Scoped Department Access</span>
        </div>
      </div>
    </div>
  );
}
