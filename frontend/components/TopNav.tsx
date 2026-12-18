"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Bell, FileText, Image as ImageIcon, Landmark, LogIn, LogOut, Mail, UserRound, Users } from "lucide-react";
import { useApp } from "../context/AppContext";
import { INITIAL_NOTIFICATIONS } from "../data/mockData";

export type Tab = "scan" | "complaint" | "board" | "emails";

const TABS = [
  { id: "scan", label: "AI Photo Scan", short: "Scan", icon: ImageIcon },
  { id: "complaint", label: "File a Complaint", short: "Complaint", icon: FileText },
  { id: "board", label: "Complaints & Departments", short: "Status", icon: Users },
  { id: "emails", label: "Department Emails", short: "Emails", icon: Mail },
] as const;

// The context starts with sample notifications; only real ones from this browser are shown
const SAMPLE_IDS = new Set(INITIAL_NOTIFICATIONS.map((n) => n.id));

const iconButton =
  "relative w-11 h-11 rounded-full flex items-center justify-center text-white hover:bg-white/15 transition-colors";
const menu = "absolute right-0 mt-2 z-40 max-w-[calc(100vw-2rem)] rounded-xl bg-white border border-slate-200 shadow-lg";

export default function TopNav({ tab, onTab }: { tab: Tab; onTab: (t: Tab) => void }) {
  const { currentUser, logout, notifications, markAllNotificationsRead } = useApp();
  const [open, setOpen] = useState<"activity" | "account" | null>(null);
  const menus = useRef<HTMLDivElement>(null);

  const activity = notifications.filter((n) => !SAMPLE_IDS.has(n.id));
  const unread = activity.some((n) => !n.isRead);

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (!menus.current?.contains(e.target as Node)) setOpen(null);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(null);
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <header className="sticky top-0 z-30 bg-blue-800 text-white shadow-md">
      <div className="max-w-[1520px] mx-auto px-4 sm:px-6 xl:px-8 flex flex-wrap xl:flex-nowrap items-center xl:gap-6">
        <div className="h-16 xl:h-[76px] flex items-center gap-3 mr-auto xl:mr-0">
          <span className="w-10 h-10 rounded-xl bg-white text-blue-800 flex items-center justify-center">
            <Landmark className="w-5 h-5" />
          </span>
          <span className="leading-tight">
            <span className="block text-base font-bold">CivicCare</span>
            <span className="block text-[13px] text-blue-100 whitespace-nowrap">Civic Case Management System</span>
          </span>
        </div>

        {/* Wide screens: in the bar. Smaller screens: a second row. */}
        <nav
          aria-label="Main"
          className="order-last xl:order-none w-full xl:w-auto xl:flex-1 grid grid-cols-4 xl:flex gap-1 pb-2 xl:pb-0"
        >
          {TABS.map(({ id, label, short, icon: Icon }) => (
            <button
              key={id}
              type="button"
              aria-current={tab === id ? "page" : undefined}
              onClick={() => onTab(id)}
              className={`min-h-11 px-1 lg:px-4 rounded-lg flex flex-col sm:flex-row items-center justify-center gap-1 sm:gap-2 text-xs sm:text-sm xl:text-[15px] font-medium whitespace-nowrap transition-colors ${
                tab === id ? "bg-white text-blue-800" : "text-blue-50 hover:bg-white/15"
              }`}
            >
              <Icon className="w-[18px] h-[18px] shrink-0" />
              <span className="lg:hidden">{short}</span>
              <span className="hidden lg:inline">{label}</span>
            </button>
          ))}
        </nav>

        <div ref={menus} className="flex items-center gap-1">
          <div className="relative">
            <button
              type="button"
              aria-label={unread ? "Activity, new items" : "Activity"}
              aria-expanded={open === "activity"}
              onClick={() => {
                setOpen(open === "activity" ? null : "activity");
                if (unread) markAllNotificationsRead();
              }}
              className={iconButton}
            >
              <Bell className="w-5 h-5" />
              {unread && <span className="absolute top-2.5 right-2.5 w-2.5 h-2.5 rounded-full bg-rose-500 border-2 border-blue-800" />}
            </button>
            {open === "activity" && (
              <div className={`${menu} w-80 -mr-12 sm:mr-0`}>
                <p className="px-4 py-3 border-b border-slate-100 text-sm font-semibold text-slate-900">Activity</p>
                {activity.length === 0 ? (
                  <p className="px-4 py-5 text-sm text-slate-600">Nothing yet. Your scans are listed here.</p>
                ) : (
                  <ul className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                    {activity.map((n) => (
                      <li key={n.id} className="px-4 py-3">
                        <p className="text-sm font-medium text-slate-900">{n.title}</p>
                        <p className="text-xs text-slate-600 mt-0.5 break-words">{n.message}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>

          <div className="relative">
            <button
              type="button"
              aria-label="Account"
              aria-expanded={open === "account"}
              onClick={() => setOpen(open === "account" ? null : "account")}
              className={iconButton}
            >
              <span className="w-9 h-9 rounded-full bg-white text-blue-800 text-sm font-semibold flex items-center justify-center">
                {currentUser ? currentUser.name.charAt(0).toUpperCase() : <UserRound className="w-5 h-5" />}
              </span>
            </button>
            {open === "account" && (
              <div className={`${menu} w-60 p-2`}>
                {currentUser ? (
                  <>
                    <p className="px-3 pt-2 text-sm font-semibold text-slate-900 truncate">{currentUser.name}</p>
                    <p className="px-3 pb-2 text-xs text-slate-600 truncate">{currentUser.email}</p>
                    <button
                      type="button"
                      onClick={() => {
                        setOpen(null);
                        logout();
                      }}
                      className="w-full min-h-11 px-3 rounded-lg flex items-center gap-2 text-sm text-rose-700 hover:bg-rose-50"
                    >
                      <LogOut className="w-4 h-4" />
                      Sign out
                    </button>
                  </>
                ) : (
                  <Link
                    href="/login/superadmin"
                    className="min-h-11 px-3 rounded-lg flex items-center gap-2 text-sm text-slate-800 hover:bg-slate-100"
                  >
                    <LogIn className="w-4 h-4" />
                    Admin sign in
                  </Link>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
