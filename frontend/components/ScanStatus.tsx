import React from "react";
import { Building2, Check, ScanEye, ScanLine, Video } from "lucide-react";

const STEPS = ["Upload Evidence", "Location", "AI Classification", "Register Grievance"];

/** `current` is the active step (0-based); STEPS.length means everything is finished */
export function ScanSteps({ current }: { current: number }) {
  return (
    <ol className="hidden md:flex items-center justify-center gap-3 text-sm xl:text-[15px]">
      {STEPS.map((label, i) => (
        <li
          key={label}
          aria-current={i === current ? "step" : undefined}
          className={`flex items-center gap-2 whitespace-nowrap ${
            i === current ? "font-semibold text-slate-900" : i < current ? "font-medium text-blue-700" : "text-slate-600"
          }`}
        >
          {i > 0 && <span aria-hidden className={`w-5 xl:w-10 h-px mr-1 ${i <= current ? "bg-blue-600" : "bg-slate-300"}`} />}
          {i < current && <Check className="w-4 h-4" aria-label="Done" />}
          <span>
            <span className="hidden lg:inline">Step </span>
            {i + 1}: {label}
          </span>
        </li>
      ))}
    </ol>
  );
}

export interface SnapshotRow {
  text: string;
  state: "waiting" | "running" | "done";
  /** 0..100 when the server reports real progress (videos); without it a running bar just moves */
  percent?: number;
}

/** Side panel: what has really happened so far. A bar is only full once that stage is confirmed. */
export function MediaSnapshot({ media, vision, routing }: { media: SnapshotRow; vision: SnapshotRow; routing: SnapshotRow }) {
  const rows = [
    { title: "Photo / Video", icon: Video, ...media },
    { title: "Civic Vision AI", icon: ScanEye, ...vision },
    { title: "Department", icon: Building2, ...routing },
  ];
  return (
    <section className="bg-white border border-slate-200 rounded-xl p-4 md:p-5 shadow-sm">
      <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
        <ScanLine className="w-5 h-5 text-blue-600" />
        Media Snapshot
      </h2>
      <ul className="mt-4 space-y-3" aria-live="polite">
        {rows.map(({ title, icon: Icon, text, state, percent }) => (
          <li key={title} className="flex gap-3 p-3 rounded-lg border border-slate-200 bg-slate-50/60">
            <span
              className={`w-9 h-9 shrink-0 rounded-lg flex items-center justify-center ${
                state === "waiting" ? "bg-slate-200/70 text-slate-600" : "bg-blue-100 text-blue-700"
              }`}
            >
              <Icon className="w-5 h-5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-slate-900">{title}</p>
              <p className="text-xs text-slate-600 break-words">{text}</p>
              <div aria-hidden className="mt-2 h-1.5 rounded-full bg-slate-200 overflow-hidden">
                {state === "done" && <div className="h-full rounded-full bg-emerald-600" />}
                {state === "running" && (
                  <div
                    className={`h-full rounded-full bg-blue-600 ${percent === undefined ? "scan-progress w-1/3" : "transition-all"}`}
                    style={percent === undefined ? undefined : { width: `${percent}%` }}
                  />
                )}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
