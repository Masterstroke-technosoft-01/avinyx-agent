"use client";

import React, { useState, useMemo } from "react";
import {
  UserPlus,
  CheckCircle2,
  AlertTriangle,
  Building2,
  Mail,
  Lock,
  Phone,
  BadgeCheck,
  Briefcase,
  User,
  Users,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { DEPT_CODE_PREFIX } from "../data/departments";
import { Department } from "../types";

interface WorkerRegistrationPanelProps {
  department: Department;
  compact?: boolean;
  onSuccess?: () => void;
}

export default function WorkerRegistrationPanel({
  department,
  compact = false,
  onSuccess,
}: WorkerRegistrationPanelProps) {
  const { employees, cases, registerWorker } = useApp();

  const deptEmployees = useMemo(
    () => employees.filter((e) => e.department === department),
    [employees, department]
  );

  const prefix = DEPT_CODE_PREFIX[department] || "DEPT";
  const suggestedCode = `${prefix}-${101 + deptEmployees.length}`;

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [phone, setPhone] = useState("");
  const [employeeCode, setEmployeeCode] = useState("");
  const [designation, setDesignation] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);

    const codeToUse = (employeeCode || suggestedCode).trim().toUpperCase();
    if (!fullName.trim() || !email.trim() || !password || !designation.trim()) {
      setErrorMsg("Please fill in full name, email, password, and designation.");
      return;
    }

    setSubmitting(true);
    try {
      const result = await registerWorker({
        fullName: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
        phone: phone.trim() || undefined,
        department,
        employeeCode: codeToUse,
        designation: designation.trim(),
      });

      if (!result.ok) {
        setErrorMsg(result.message);
      } else {
        setSuccessMsg(result.message);
        setFullName("");
        setEmail("");
        setPassword("");
        setPhone("");
        setEmployeeCode("");
        setDesignation("");
        onSuccess?.();
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className={compact ? "space-y-4" : "grid grid-cols-1 lg:grid-cols-12 gap-5"}>
      {/* Registration Form */}
      <div
        className={`${
          compact ? "" : "lg:col-span-5"
        } bg-white border border-slate-200 rounded-lg p-5 shadow-xs space-y-4`}
      >
        <div className="flex items-start justify-between gap-3 pb-3 border-b border-slate-100">
          <div>
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <UserPlus className="w-4 h-4 text-blue-600" />
              <span>Register Department Worker</span>
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Onboard field officers directly into {department}
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 shrink-0">
            <Building2 className="w-3.5 h-3.5" />
            <span>{department}</span>
          </span>
        </div>

        {errorMsg && (
          <div className="p-2.5 bg-rose-50 border border-rose-200 rounded-md flex items-start gap-2 text-xs text-rose-700">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{errorMsg}</span>
          </div>
        )}

        {successMsg && (
          <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-md flex items-start gap-2 text-xs text-emerald-700">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{successMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-semibold text-slate-600 block mb-1">
                Department (Locked)
              </label>
              <div className="relative">
                <Building2 className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={department}
                  readOnly
                  className="w-full pl-8 pr-3 py-1.5 bg-slate-100 border border-slate-200 rounded-md text-xs font-semibold text-slate-700 cursor-not-allowed"
                />
              </div>
            </div>

            <div>
              <label className="text-[11px] font-semibold text-slate-600 block mb-1">
                Employee Code
              </label>
              <div className="relative">
                <BadgeCheck className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={employeeCode}
                  onChange={(e) => setEmployeeCode(e.target.value)}
                  placeholder={suggestedCode}
                  className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-xs font-mono text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-semibold text-slate-600 block mb-1">
                Full Name *
              </label>
              <div className="relative">
                <User className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Rohan Deshmukh"
                  className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
              </div>
            </div>

            <div>
              <label className="text-[11px] font-semibold text-slate-600 block mb-1">
                Designation *
              </label>
              <div className="relative">
                <Briefcase className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  required
                  value={designation}
                  onChange={(e) => setDesignation(e.target.value)}
                  placeholder="e.g. Field Inspector"
                  className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-semibold text-slate-600 block mb-1">
                Official Email *
              </label>
              <div className="relative">
                <Mail className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="worker@civic.gov"
                  className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
              </div>
            </div>

            <div>
              <label className="text-[11px] font-semibold text-slate-600 block mb-1">
                Phone Number
              </label>
              <div className="relative">
                <Phone className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+91 98000 12345"
                  className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
              </div>
            </div>
          </div>

          <div>
            <label className="text-[11px] font-semibold text-slate-600 block mb-1">
              Temporary Login Password *
            </label>
            <div className="relative">
              <Lock className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2 px-4 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-md text-xs font-semibold flex items-center justify-center gap-2 transition cursor-pointer"
          >
            <UserPlus className="w-3.5 h-3.5" />
            <span>{submitting ? "Registering Worker..." : `Register ${department} Worker`}</span>
          </button>
        </form>
      </div>

      {/* Live Department Worker Directory (only shown side-by-side on dedicated portal page) */}
      {!compact && (
        <div className="lg:col-span-7 bg-white border border-slate-200 rounded-lg overflow-hidden shadow-xs flex flex-col">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Users className="w-4 h-4 text-emerald-600" />
                <span>{department} Registered Workers</span>
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Active field personnel available for case dispatch in {department}
              </p>
            </div>
            <span className="text-xs font-mono font-semibold text-slate-700 bg-slate-100 px-2.5 py-1 rounded">
              {deptEmployees.length} Workers
            </span>
          </div>

          <div className="overflow-x-auto flex-1">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold text-[11px]">
                <tr>
                  <th className="py-2.5 px-4">Worker</th>
                  <th className="py-2.5 px-4">Code</th>
                  <th className="py-2.5 px-4">Designation</th>
                  <th className="py-2.5 px-4">Phone</th>
                  <th className="py-2.5 px-4">Cases</th>
                  <th className="py-2.5 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {deptEmployees.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-10 text-center text-slate-400">
                      No workers registered in {department} yet. Use the form to add one.
                    </td>
                  </tr>
                ) : (
                  deptEmployees.map((emp) => {
                    const liveAssigned = cases.filter(
                      (c) => c.department === department && c.assignedEmployee === emp.id
                    ).length;
                    return (
                      <tr key={emp.id} className="hover:bg-slate-50/70 transition">
                        <td className="py-2.5 px-4">
                          <div className="font-semibold text-slate-900">{emp.name}</div>
                          <div className="text-[11px] font-mono text-slate-400">{emp.email}</div>
                        </td>
                        <td className="py-2.5 px-4 font-mono text-[11px] text-slate-700">
                          {emp.employeeCode || "STAFF"}
                        </td>
                        <td className="py-2.5 px-4 text-slate-700">{emp.designation}</td>
                        <td className="py-2.5 px-4 font-mono text-[11px] text-slate-600">
                          {emp.phone}
                        </td>
                        <td className="py-2.5 px-4 font-mono font-semibold text-slate-800">
                          {Math.max(emp.assignedCasesCount, liveAssigned)}
                        </td>
                        <td className="py-2.5 px-4">
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
                            <span>{emp.status === "busy" ? "Busy" : "Active"}</span>
                          </span>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
