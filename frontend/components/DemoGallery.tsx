"use client";

import React, { useState } from "react";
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

// Phone view: the 3 photos of a use case lie on top of each other, first one in front
const STACK = ["z-30 left-0 top-2", "z-20 left-1.5 top-1 opacity-90", "z-10 left-3 top-0 opacity-80"];

const DEMO_VIDEO: DemoItem = { name: "demo_dashcam_pothole.mp4", url: "/demo/dashcam_pothole.mp4", type: "video/mp4" };

// Runs when a use case is opened: its photos may be below the edge of the phone screen
const scrollToOpened = (el: HTMLDivElement | null) => el?.scrollIntoView({ behavior: "smooth", block: "nearest" });

export default function DemoGallery({
  selected,
  disabled,
  onSelect,
}: {
  selected: string | null;
  disabled: boolean;
  onSelect: (item: DemoItem) => void;
}) {
  const [openKey, setOpenKey] = useState<string | null>(null); // phone view: use case whose 3 photos are shown

  const ring = (name: string) =>
    selected === name ? "border-blue-600 ring-2 ring-blue-500" : "border-slate-200 hover:border-blue-400";

  const imageButtons = (key: string, label: string, height: string) =>
    SAMPLES.map((n) => {
      const item = demoImage(key, n);
      return (
        <button
          key={n}
          type="button"
          disabled={disabled}
          aria-pressed={selected === item.name}
          onClick={() => onSelect(item)}
          className={`${height} rounded-md overflow-hidden border transition disabled:opacity-50 disabled:cursor-not-allowed ${ring(item.name)}`}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={item.url} alt={`${label} sample ${n}`} loading="lazy" className="w-full h-full object-cover" />
        </button>
      );
    });

  const videoButton = (height: string) => (
    <button
      type="button"
      disabled={disabled}
      aria-label="Dashcam video sample"
      aria-pressed={selected === DEMO_VIDEO.name}
      onClick={() => onSelect(DEMO_VIDEO)}
      className={`relative block w-full ${height} rounded-md overflow-hidden border transition disabled:opacity-50 disabled:cursor-not-allowed ${ring(DEMO_VIDEO.name)}`}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/demo/dashcam_pothole_poster.jpg" alt="" loading="lazy" className="w-full h-full object-cover" />
      <span className="absolute inset-0 flex items-center justify-center bg-slate-950/30">
        <Play className="w-5 h-5 text-white fill-white" />
      </span>
    </button>
  );

  const openGroup = DEMO_GROUPS.find((g) => g.key === openKey);

  return (
    <section className="bg-white border border-slate-200 rounded-lg p-4 md:p-5 shadow-2xs">
      <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
        <Images className="w-4 h-4 text-blue-600" /> Demo Samples
      </h2>

      {/* Phone: overlapping photos + use case name; tap one to choose between its 3 photos */}
      <div className="md:hidden mt-3">
        <div className="grid grid-cols-4 gap-x-3 gap-y-3">
          {DEMO_GROUPS.map((g) => (
            <button
              key={g.key}
              type="button"
              aria-expanded={openKey === g.key}
              onClick={() => setOpenKey(openKey === g.key ? null : g.key)}
              className="min-w-0 flex flex-col justify-start items-stretch text-center"
            >
              <span className="relative block h-14">
                {SAMPLES.map((n, i) => (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    key={n}
                    src={demoImage(g.key, n).url}
                    alt=""
                    loading="lazy"
                    className={`absolute ${STACK[i]} w-[calc(100%-0.75rem)] h-12 object-cover rounded-md border border-white shadow-sm`}
                  />
                ))}
              </span>
              <span
                className={`block mt-1 text-[11px] leading-tight font-semibold ${
                  openKey === g.key ? "text-blue-700" : "text-slate-700"
                }`}
              >
                {g.label}
              </span>
            </button>
          ))}
          <div className="min-w-0 text-center">
            <div className="pt-2">{videoButton("h-12")}</div>
            <span className="block mt-1 text-[11px] leading-tight font-semibold text-slate-700">Dashcam Video</span>
          </div>
        </div>
        {openGroup && (
          <div
            key={openGroup.key}
            ref={scrollToOpened}
            className="mt-3 pt-3 border-t border-slate-100 grid grid-cols-3 gap-2 scroll-mb-4"
          >
            {imageButtons(openGroup.key, openGroup.label, "h-20")}
          </div>
        )}
      </div>

      {/* Tablet / desktop: every photo visible */}
      <div className="hidden md:block">
        <p className="text-xs text-slate-500 mt-1">
          Choose a sample, then press the scan button. The scan is real: it files a case and emails the department. Each
          sample is given a random test location in Pune.
        </p>
        <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3">
          {DEMO_GROUPS.map((g) => (
            <div key={g.key}>
              <h3 className="text-xs font-semibold text-slate-700 mb-1">{g.label}</h3>
              <div className="grid grid-cols-3 gap-1.5">{imageButtons(g.key, g.label, "h-16")}</div>
            </div>
          ))}
          <div>
            <h3 className="text-xs font-semibold text-slate-700 mb-1">Dashcam Video (20 s)</h3>
            {videoButton("h-16")}
          </div>
        </div>
      </div>
    </section>
  );
}
