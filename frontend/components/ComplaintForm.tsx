"use client";

import React, { useRef, useState } from "react";
import {
  FileText,
  MapPin,
  Navigation,
  Camera,
  Upload,
  X,
  Send,
  CheckCircle2,
  AlertTriangle,
  Building2,
  RefreshCw,
  Loader2,
} from "lucide-react";
import { PUNE_PMC_WARDS } from "../data/wards";
import CameraCapture from "./CameraCapture";
import {
  BackendOfflineError,
  QueuedComplaint,
  enqueueOfflineComplaint,
  submitCaseFormData,
} from "../lib/offlineQueue";

type CaseResult = {
  id: string;
  title: string;
  status: string;
  ward?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  ai_severity?: number | null;
  ai_intent?: string | null;
  assigned_department?: string | null;
  created_at: string;
};

const SEVERITY_LABEL = (s?: number | null) =>
  s == null ? "Pending" : s >= 9 ? "Critical" : s >= 7 ? "High" : s >= 4 ? "Medium" : "Low";

const SEVERITY_STYLE = (s?: number | null) =>
  s == null
    ? "bg-slate-100 text-slate-700 border-slate-200"
    : s >= 9
    ? "bg-red-50 text-red-700 border-red-200"
    : s >= 7
    ? "bg-orange-50 text-orange-700 border-orange-200"
    : s >= 4
    ? "bg-amber-50 text-amber-700 border-amber-200"
    : "bg-emerald-50 text-emerald-700 border-emerald-200";

const prettyIntent = (i?: string | null) =>
  (i || "under_review").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export default function ComplaintForm() {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [address, setAddress] = useState("");
  const [ward, setWard] = useState<string>(PUNE_PMC_WARDS[0]);
  const [latitude, setLatitude] = useState<string>("");
  const [longitude, setLongitude] = useState<string>("");
  const [gpsStatus, setGpsStatus] = useState<"idle" | "locating" | "ok" | "error">("idle");
  const [gpsAccuracy, setGpsAccuracy] = useState<number | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CaseResult | null>(null);
  const [queuedResult, setQueuedResult] = useState<QueuedComplaint | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const handleUseGPS = () => {
    setError(null);
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setGpsStatus("error");
      setError("This browser does not support GPS location.");
      return;
    }
    setGpsStatus("locating");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLatitude(pos.coords.latitude.toFixed(6));
        setLongitude(pos.coords.longitude.toFixed(6));
        setGpsAccuracy(Math.round(pos.coords.accuracy));
        setGpsStatus("ok");
      },
      (err) => {
        setGpsStatus("error");
        setError(
          err.code === err.PERMISSION_DENIED
            ? "Location permission denied. Allow location access in your browser, or type the address instead."
            : "Could not get your location. Please type the address instead."
        );
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 }
    );
  };

  const reset = () => {
    setTitle("");
    setDescription("");
    setAddress("");
    setLatitude("");
    setLongitude("");
    setGpsStatus("idle");
    setGpsAccuracy(null);
    setFile(null);
    setError(null);
    setResult(null);
    setQueuedResult(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!title.trim() || !description.trim()) {
      setError("Please enter a title and describe the problem.");
      return;
    }
    if (!address.trim() && (!latitude || !longitude)) {
      setError("Please add a location: type an address / landmark, or use your current GPS location.");
      return;
    }

    const fullDescription = address.trim()
      ? `${description.trim()}\n\nLocation / Landmark: ${address.trim()}`
      : description.trim();

    const fd = new FormData();
    fd.append("title", title.trim());
    fd.append("description", fullDescription);
    if (ward) fd.append("ward", ward);
    if (latitude && longitude) {
      fd.append("latitude", latitude);
      fd.append("longitude", longitude);
    }
    if (file) fd.append("file", file);

    setSubmitting(true);
    try {
      const created = await submitCaseFormData<CaseResult>("/cases", fd);
      setResult(created);
    } catch (err) {
      if (err instanceof BackendOfflineError) {
        const queued = await enqueueOfflineComplaint({
          kind: "complaint",
          title: title.trim(),
          description: fullDescription,
          ward: ward || undefined,
          latitude: latitude || undefined,
          longitude: longitude || undefined,
          file: file || undefined,
          fileName: file?.name,
          fileType: file?.type,
        });
        setQueuedResult(queued);
      } else {
        setError(err instanceof Error ? err.message : "Could not submit the complaint.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  // ---------------- Queued confirmation view ----------------
  if (queuedResult) {
    return (
      <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-6 shadow-2xs max-w-3xl mx-auto">
        <div className="flex items-center gap-3 pb-4 border-b border-slate-100">
          <CheckCircle2 className="w-8 h-8 text-emerald-600 shrink-0" />
          <div>
            <h2 className="text-lg font-bold text-slate-900">Complaint registered</h2>
            <p className="text-xs text-slate-600">
              Reference <span className="font-mono font-semibold">#{queuedResult.id.slice(-8)}</span> has been saved and
              queued for AI triage processing.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 py-5 text-xs">
          <div className="border border-slate-200 rounded p-3">
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono">Title</div>
            <div className="text-sm font-semibold text-slate-900 mt-1">{queuedResult.title}</div>
          </div>
          <div className="border border-slate-200 rounded p-3">
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono">Location</div>
            <div className="text-sm text-slate-900 mt-1">{queuedResult.ward || "—"}</div>
            {queuedResult.latitude && queuedResult.longitude && (
              <div className="text-[11px] font-mono text-slate-500">
                {queuedResult.latitude}, {queuedResult.longitude}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>
            Status: <span className="font-semibold text-slate-700">Pending</span>
          </span>
          <button
            onClick={reset}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 px-4 py-2 rounded"
          >
            <RefreshCw className="w-4 h-4" />
            File another complaint
          </button>
        </div>
      </div>
    );
  }

  // ---------------- Success view ----------------
  if (result) {
    return (
      <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-6 shadow-2xs max-w-3xl mx-auto">
        <div className="flex items-center gap-3 pb-4 border-b border-slate-100">
          <CheckCircle2 className="w-8 h-8 text-emerald-600 shrink-0" />
          <div>
            <h2 className="text-lg font-bold text-slate-900">Complaint registered</h2>
            <p className="text-xs text-slate-600">
              Ticket <span className="font-mono font-semibold">#{result.id.slice(0, 8).toUpperCase()}</span> has been
              filed and routed by the AI triage agents.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 py-5">
          <div className="border border-slate-200 rounded p-3">
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono">Detected issue</div>
            <div className="text-sm font-semibold text-slate-900 mt-1">{prettyIntent(result.ai_intent)}</div>
          </div>
          <div className="border border-slate-200 rounded p-3">
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono">Severity</div>
            <span className={`inline-block mt-1 text-xs font-semibold px-2 py-0.5 rounded border ${SEVERITY_STYLE(result.ai_severity)}`}>
              {SEVERITY_LABEL(result.ai_severity)}
              {result.ai_severity != null ? ` (${result.ai_severity}/10)` : ""}
            </span>
          </div>
          <div className="border border-slate-200 rounded p-3">
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono">Department</div>
            <div className="text-sm font-semibold text-slate-900 mt-1 flex items-center gap-1.5">
              <Building2 className="w-4 h-4 text-blue-600" />
              {result.assigned_department || "Pending assignment"}
            </div>
          </div>
          <div className="border border-slate-200 rounded p-3">
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-mono">Location</div>
            <div className="text-sm text-slate-900 mt-1">{result.ward || "—"}</div>
            {result.latitude != null && result.longitude != null && (
              <div className="text-[11px] font-mono text-slate-500">
                {result.latitude.toFixed(5)}, {result.longitude.toFixed(5)}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>Status: <span className="font-semibold text-slate-700">{result.status}</span></span>
          <button
            onClick={reset}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 px-4 py-2 rounded"
          >
            <RefreshCw className="w-4 h-4" />
            File another complaint
          </button>
        </div>
      </div>
    );
  }

  // ---------------- Form view ----------------
  return (
    <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-2 gap-4 md:gap-6">
      {/* Complaint details */}
      <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-5 shadow-2xs space-y-4">
        <h2 className="text-sm font-bold text-slate-900 pb-3 border-b border-slate-100 flex items-center gap-2">
          <FileText className="w-4 h-4 text-blue-600" />
          <span>Complaint Details</span>
        </h2>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Title *</label>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={150}
            placeholder="e.g. Large pothole near bus stop"
            className="w-full px-3 py-2 text-base md:text-sm rounded border border-slate-300 focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Describe the problem *</label>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={6}
            placeholder="What is the issue, how long has it been there, is anyone at risk?"
            className="w-full px-3 py-2 text-base md:text-sm rounded border border-slate-300 focus:border-blue-500 focus:ring-1 focus:ring-blue-500 resize-y"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Photo / video (optional)</label>
          {file ? (
            <div className="flex items-center justify-between text-xs border border-slate-200 rounded px-3 py-2 bg-slate-50">
              <span className="truncate">{file.name}</span>
              <button type="button" onClick={() => setFile(null)} className="text-slate-500 hover:text-red-600" aria-label="Remove file">
                <X className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <CameraCapture
                  onCapture={setFile}
                  className="w-full text-sm md:text-xs font-medium text-blue-700 border border-blue-200 bg-blue-50/70 hover:bg-blue-100/70 py-3 rounded flex items-center justify-center gap-1.5"
                >
                  <Camera className="w-4 h-4" />
                  Take photo
                </CameraCapture>
                <button
                  type="button"
                  onClick={() => fileInput.current?.click()}
                  className="w-full text-sm md:text-xs font-medium text-slate-700 border border-dashed border-slate-300 hover:border-blue-400 hover:bg-blue-50/50 py-3 rounded flex items-center justify-center gap-1.5"
                >
                  <Upload className="w-4 h-4" />
                  Attach a file
                </button>
              </div>
              <p className="text-[11px] text-slate-500 mt-1">AI Vision will also analyse it.</p>
            </>
          )}
          <input
            ref={fileInput}
            type="file"
            accept="image/*,video/*"
            className="hidden"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </div>
      </div>

      {/* Location */}
      <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-5 shadow-2xs space-y-4 flex flex-col">
        <h2 className="text-sm font-bold text-slate-900 pb-3 border-b border-slate-100 flex items-center gap-2">
          <MapPin className="w-4 h-4 text-blue-600" />
          <span>Location *</span>
        </h2>

        <button
          type="button"
          onClick={handleUseGPS}
          disabled={gpsStatus === "locating"}
          className="w-full text-sm font-medium text-blue-700 bg-blue-50/70 hover:bg-blue-100/70 border border-blue-200 py-2.5 rounded flex items-center justify-center gap-2 disabled:opacity-60"
        >
          {gpsStatus === "locating" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Navigation className="w-4 h-4" />}
          {gpsStatus === "locating" ? "Getting your location…" : "Use my current location (GPS)"}
        </button>
        {gpsStatus === "ok" && (
          <p className="text-[11px] text-emerald-700 -mt-2">
            Location captured{gpsAccuracy != null ? ` (±${gpsAccuracy} m)` : ""}.
          </p>
        )}

        <div className="flex items-center gap-3 text-[11px] text-slate-400 uppercase tracking-wide">
          <div className="flex-1 h-px bg-slate-200" /> or type it <div className="flex-1 h-px bg-slate-200" />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Address / landmark</label>
          <input
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="e.g. Opposite City Pride, Karve Road"
            className="w-full px-3 py-2 text-base md:text-sm rounded border border-slate-300 focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Ward</label>
          <select
            value={ward}
            onChange={(e) => setWard(e.target.value)}
            className="w-full px-3 py-2 text-base md:text-sm rounded border border-slate-300 bg-white focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
          >
            {PUNE_PMC_WARDS.map((w) => (
              <option key={w} value={w}>
                {w}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Latitude</label>
            <input
              type="number"
              step="any"
              value={latitude}
              onChange={(e) => setLatitude(e.target.value)}
              placeholder="18.5204"
              className="w-full px-3 py-2 text-base md:text-xs rounded border border-slate-300 font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Longitude</label>
            <input
              type="number"
              step="any"
              value={longitude}
              onChange={(e) => setLongitude(e.target.value)}
              placeholder="73.8567"
              className="w-full px-3 py-2 text-base md:text-xs rounded border border-slate-300 font-mono"
            />
          </div>
        </div>

        <div className="flex-1" />

        {error && (
          <div className="flex items-start gap-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded p-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-px" />
            <span>{error}</span>
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="w-full text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 py-2.5 rounded flex items-center justify-center gap-2 disabled:opacity-60"
        >
          {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
          {submitting ? "Submitting…" : "Submit Complaint"}
        </button>
      </div>
    </form>
  );
}
