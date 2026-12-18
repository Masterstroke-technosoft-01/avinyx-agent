"use client";

import React from "react";
import { Images, Play } from "lucide-react";

export type DemoItem = { name: string; url: string; type: "image/jpeg" | "video/mp4" };

// Files live in public/demo. Every one was checked with the live models and gives the hazard it is listed under.
const DEMO_GROUPS = [
  { key: "pothole", label: "Pothole" },
  { key: "garbage", label: "Garbage" },
  { key: "flooding", label: "Flooding" },
  { key: "manhole", label: "Open Manhole" },
  { key: "burst", label: "Pipeline Burst" },
  { key: "fire", label: "Fire" },
  { key: "traffic", label: "Traffic" },
];

const SAMPLES = [1, 2, 3];
const demoImage = (key: string, n: number): DemoItem => ({
  name: `demo_${key}_${n}.jpg`,
  url: `/demo/${key}_${n}.jpg`,
  type: "image/jpeg",
});

const DEMO_VIDEO: DemoItem = { name: "demo_dashcam_pothole.mp4", url: "/demo/dashcam_pothole.mp4", type: "video/mp4" };

export default function DemoGallery({
  selected,
  disabled,
  onSelect,
}: {
  selected: string | null;
  disabled: boolean;
  onSelect: (item: DemoItem) => void;
}) {
  const openGroup = DEMO_GROUPS.find((g) => SAMPLES.some((n) => demoImage(g.key, n).name === selected));

  const chip = (active: boolean) =>
    `min-h-11 pl-1.5 pr-3.5 rounded-lg border bg-white flex items-center gap-2.5 text-sm font-medium text-slate-800 transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
      active ? "border-blue-600 ring-1 ring-blue-600" : "border-slate-200 hover:border-blue-400"
    }`;

  return (
    <section className="bg-white border border-slate-200 rounded-xl p-4 md:p-5 shadow-sm">
      <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
        <Images className="w-5 h-5 text-blue-600" /> Demo Samples
      </h2>
      <p className="text-sm text-slate-600 mt-1">
        Choose a sample, then press the scan button. The scan is real: it files a case at a random test location and
        emails the department.
      </p>

      <div className="mt-3 flex flex-wrap gap-2.5">
        {DEMO_GROUPS.map((g) => (
          <button
            key={g.key}
            type="button"
            disabled={disabled}
            aria-pressed={openGroup?.key === g.key}
            onClick={() => onSelect(demoImage(g.key, 1))}
            className={chip(openGroup?.key === g.key)}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={demoImage(g.key, 1).url} alt="" loading="lazy" className="w-9 h-8 rounded-md object-cover" />
            {g.label}
          </button>
        ))}
        <button
          type="button"
          disabled={disabled}
          aria-pressed={selected === DEMO_VIDEO.name}
          onClick={() => onSelect(DEMO_VIDEO)}
          className={chip(selected === DEMO_VIDEO.name)}
        >
          <span className="relative">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/demo/dashcam_pothole_poster.jpg" alt="" loading="lazy" className="w-9 h-8 rounded-md object-cover" />
            <span className="absolute inset-0 rounded-md flex items-center justify-center bg-slate-950/35">
              <Play className="w-3.5 h-3.5 text-white fill-white" />
            </span>
          </span>
          Dashcam Video
        </button>
      </div>

      {openGroup && (
        <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center gap-2.5">
          <span className="text-sm text-slate-600 w-full sm:w-auto">{openGroup.label} photos:</span>
          {SAMPLES.map((n) => {
            const item = demoImage(openGroup.key, n);
            return (
              <button
                key={n}
                type="button"
                disabled={disabled}
                aria-pressed={selected === item.name}
                onClick={() => onSelect(item)}
                className={`w-20 h-14 rounded-lg overflow-hidden border-2 transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
                  selected === item.name ? "border-blue-600" : "border-transparent hover:border-blue-300"
                }`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={item.url} alt={`${openGroup.label} sample ${n}`} loading="lazy" className="w-full h-full object-cover" />
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
