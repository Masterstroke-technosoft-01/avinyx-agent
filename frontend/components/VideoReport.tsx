"use client";

import React, { useEffect, useMemo, useRef } from "react";
import { Download, FileText, MapPin } from "lucide-react";
import type { Map as LeafletMap } from "leaflet";
import DetectionOverlay, { normalizeBoxes } from "./DetectionOverlay";
import { areaOrConfidence } from "../lib/coverage";

type Gps = { lat: number; lon: number; speed_kmh?: number | null };
export type VideoReportEvent = {
  intent: string;
  start_s: number;
  end_s: number;
  frames: number;
  frame_s: number;
  confirmed?: boolean;
  confidence?: number;
  image_url?: string;
  boxes?: unknown[];
  gps?: Gps;
};
/** "About 12%", or "AI confidence 93%" when the area cannot be measured */
function areaText(r: VideoReportEvent) {
  const { label, value } = areaOrConfidence(normalizeBoxes(r.boxes), r.confidence);
  return label === "Area covered" ? value : `${label} ${value}`;
}
export type VideoReportData = {
  frames_analyzed?: number;
  duration_s?: number | null;
  analysis_seconds?: number;
  event_counts?: Record<string, number>;
  events?: VideoReportEvent[];
  gps_track?: Array<Gps & { t: number }>;
  route_km?: number;
};

type Props = {
  data: VideoReportData;
  videoName: string;
  uploadUrl: (u?: string) => string;
  prettyIntent: (i: string) => string;
  formatClock: (s: number) => string;
};

const COLORS: Record<string, string> = {
  road_hazard_pothole: "#a855f7",
  sanitation_waste_overflow: "#16a34a",
  water_drainage_issue: "#2563eb",
  traffic_congestion: "#ea580c",
};
const colorOf = (i: string) => COLORS[i] || "#dc2626";
const mapsLink = (g: Gps) => `https://www.google.com/maps?q=${g.lat},${g.lon}`;

/** Road-survey report for an analysed video: summary, route map with every sighting, and a table with snapshots.
 *  "Download PDF" prints only this section (browser "Save as PDF"). */
export default function VideoReport({ data, videoName, uploadUrl, prettyIntent, formatClock }: Props) {
  const mapRef = useRef<HTMLDivElement | null>(null);
  const track = useMemo(() => data.gps_track || [], [data.gps_track]);
  const rows = useMemo(() => {
    const seen: Record<string, number> = {};
    return (data.events || [])
      .map((e) => {
        seen[e.intent] = (seen[e.intent] || 0) + 1;
        return { ...e, label: `${prettyIntent(e.intent)} #${seen[e.intent]}` };
      });
  }, [data.events, prettyIntent]);
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    rows.forEach((r) => (c[r.intent] = (c[r.intent] || 0) + 1));
    return Object.entries(c).sort((a, b) => b[1] - a[1]);
  }, [rows]);
  const hasGps = track.length > 0;
  const generated = useMemo(() => new Date().toLocaleString(), []);

  useEffect(() => {
    if (!hasGps || !mapRef.current) return;
    let map: LeafletMap | null = null;
    let cancelled = false;
    (async () => {
      const L = (await import("leaflet")).default;
      if (cancelled || !mapRef.current) return;
      const m = L.map(mapRef.current, { zoomControl: true, attributionControl: true });
      map = m;
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(m);
      const line = L.polyline(track.map((p) => [p.lat, p.lon] as [number, number]), { color: "#334155", weight: 4, opacity: 0.7 }).addTo(m);
      L.circleMarker([track[0].lat, track[0].lon], { radius: 6, color: "#0f172a", fillColor: "#ffffff", fillOpacity: 1 })
        .bindTooltip("Start")
        .addTo(m);
      rows.forEach((r, i) => {
        if (!r.gps) return;
        L.circleMarker([r.gps.lat, r.gps.lon], { radius: 8, color: "#ffffff", weight: 2, fillColor: colorOf(r.intent), fillOpacity: 0.95 })
          .bindTooltip(`${i + 1}. ${r.label} · ${formatClock(r.frame_s)}`)
          .addTo(m);
      });
      m.fitBounds(line.getBounds().pad(0.15));
    })();
    return () => {
      cancelled = true;
      if (map) map.remove();
    };
  }, [hasGps, track, rows, formatClock]);

  const downloadCsv = () => {
    const head = ["#", "hazard", "status", "time_in_video", "start_s", "end_s", "latitude", "longitude", "speed_kmh", "area_covered_or_confidence", "frames"];
    const lines = rows.map((r, i) =>
      [i + 1, r.label, r.confirmed === false ? "needs review" : "confirmed", formatClock(r.frame_s), r.start_s, r.end_s,
        r.gps?.lat ?? "", r.gps?.lon ?? "", r.gps?.speed_kmh ?? "", `"${areaText(r)}"`, r.frames].join(",")
    );
    const blob = new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = videoName.replace(/\.[^.]+$/, "") + "_report.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const start = track[0];
  const end = track[track.length - 1];

  return (
    <section id="video-report" className="mt-3 rounded-lg border border-slate-300 bg-white p-4 text-slate-800">
      <style>{`@media print {
        body * { visibility: hidden !important; }
        #video-report, #video-report * { visibility: visible !important; }
        #video-report { position: absolute; left: 0; top: 0; width: 100%; border: none; }
        #video-report .no-print { display: none !important; }
        #video-report .vr-row { break-inside: avoid; }
      }`}</style>

      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-200 pb-2">
        <div>
          <h3 className="text-sm font-bold flex items-center gap-1.5">
            <FileText className="w-4 h-4 text-blue-600" /> Road Survey Report
          </h3>
          <p className="text-[11px] text-slate-500 break-all">
            {videoName} · generated {generated}
          </p>
        </div>
        <div className="no-print flex gap-2">
          <button type="button" onClick={() => window.print()}
            className="px-2.5 py-1.5 rounded-md bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1">
            <Download className="w-3.5 h-3.5" /> Download PDF
          </button>
          <button type="button" onClick={downloadCsv}
            className="px-2.5 py-1.5 rounded-md border border-slate-300 hover:bg-slate-50 text-xs font-semibold">
            CSV
          </button>
        </div>
      </div>

      <dl className="mt-2 grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
        <div><dt className="text-slate-500">Video length</dt><dd className="font-semibold">{data.duration_s ? formatClock(data.duration_s) : "-"}</dd></div>
        <div><dt className="text-slate-500">Frames checked</dt><dd className="font-semibold">{data.frames_analyzed ?? "-"}</dd></div>
        <div><dt className="text-slate-500">Route length</dt><dd className="font-semibold">{hasGps && data.route_km != null ? `${data.route_km} km` : "no GPS"}</dd></div>
        <div><dt className="text-slate-500">Hazards found</dt><dd className="font-semibold">{rows.length}</dd></div>
      </dl>
      {counts.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
          {counts.map(([i, c]) => (
            <span key={i} className="px-2 py-0.5 rounded border font-semibold" style={{ borderColor: colorOf(i), color: colorOf(i) }}>
              {prettyIntent(i)}: {c}
            </span>
          ))}
        </div>
      )}
      {hasGps && start && end && (
        <p className="mt-1 text-[10px] text-slate-500">
          Start {start.lat.toFixed(4)}, {start.lon.toFixed(4)} → end {end.lat.toFixed(4)}, {end.lon.toFixed(4)} (GPS read from the dashcam overlay)
        </p>
      )}

      {hasGps ? (
        <div ref={mapRef} className="mt-2 h-64 w-full rounded border border-slate-200" />
      ) : (
        <p className="mt-2 flex items-center gap-1 text-[11px] text-slate-500">
          <MapPin className="w-3.5 h-3.5" /> No GPS in this video, so locations are given as time in the video.
        </p>
      )}

      {rows.length === 0 ? (
        <p className="mt-3 text-xs text-slate-600">No hazards found in this video.</p>
      ) : (
        <table className="mt-3 w-full text-[11px] border-collapse">
          <thead>
            <tr className="text-left text-slate-500 border-b border-slate-200">
              <th className="py-1 pr-2">#</th>
              <th className="py-1 pr-2">Hazard</th>
              <th className="py-1 pr-2">Time</th>
              <th className="py-1 pr-2">Location</th>
              <th className="py-1 pr-2">Status</th>
              <th className="py-1 pr-2">Area covered</th>
              <th className="py-1">Snapshot</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="vr-row border-b border-slate-100 align-top">
                <td className="py-1.5 pr-2 font-semibold" style={{ color: colorOf(r.intent) }}>{i + 1}</td>
                <td className="py-1.5 pr-2 font-semibold">{r.label}</td>
                <td className="py-1.5 pr-2 whitespace-nowrap">
                  {formatClock(r.frame_s)}
                  {r.end_s > r.start_s && <span className="text-slate-400"> ({formatClock(r.start_s)}–{formatClock(r.end_s)})</span>}
                </td>
                <td className="py-1.5 pr-2 whitespace-nowrap">
                  {r.gps ? (
                    <a href={mapsLink(r.gps)} target="_blank" rel="noreferrer" className="text-blue-700 underline">
                      {r.gps.lat.toFixed(4)}, {r.gps.lon.toFixed(4)}
                    </a>
                  ) : (
                    <span className="text-slate-400">-</span>
                  )}
                  {r.gps?.speed_kmh != null && <div className="text-slate-400">{r.gps.speed_kmh} km/h</div>}
                </td>
                <td className="py-1.5 pr-2 whitespace-nowrap">
                  {r.confirmed === false ? (
                    <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">Needs review</span>
                  ) : (
                    <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200">Confirmed</span>
                  )}
                </td>
                <td className="py-1.5 pr-2">{areaText(r)}</td>
                <td className="py-1.5 w-40">
                  {r.image_url ? (
                    <DetectionOverlay src={uploadUrl(r.image_url)} alt={`${r.label} at ${formatClock(r.frame_s)}`}
                      boxes={normalizeBoxes(r.boxes)} compact maxHeightClass="max-h-24" />
                  ) : (
                    <span className="text-slate-400">no image</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="mt-2 text-[10px] text-slate-400">
        One row = one sighting (consecutive frames showing the hazard). The same pothole can appear twice if it was lost
        for more than about a second. &quot;Needs review&quot; = seen in only one checked frame (about one frame per second is checked).
      </p>
    </section>
  );
}
