"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  CloudUpload,
  Copy,
  ExternalLink,
  FileImage,
  ImagePlus,
  Info,
  MapPin,
  Navigation,
  Paperclip,
  RefreshCw,
  ScanLine,
  X,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { CivicCase } from "../types";
import { PUNE_PMC_WARDS } from "../data/wards";
import CameraCapture from "./CameraCapture";
import DetectionOverlay, { normalizeBoxes } from "./DetectionOverlay";
import { areaOrConfidence } from "../lib/coverage";
import VideoReport, { VideoReportData } from "./VideoReport";
import DemoGallery, { type DemoItem } from "./DemoGallery";
import BlockchainVerify from "./BlockchainVerify";
import { PriorityBadge, StatusBadge } from "./SLABadge";
import { MediaSnapshot, ScanSteps } from "./ScanStatus";
import {
  BackendOfflineError,
  canUseLocalhostFallback,
  submitCaseFormData,
} from "../lib/offlineQueue";

/** Uploads larger than this are rejected before sending (the backend enforces the same limits). */
const MAX_UPLOAD_BYTES = 9 * 1024 * 1024;
/** Videos have no size limit: the backend analyses 60 frames per minute of video. */
const uploadLimit = (f: File) => (f.type.startsWith("video/") ? Number.POSITIVE_INFINITY : MAX_UPLOAD_BYTES);
const ANALYSIS_FAILED_MESSAGE = "Not able to analyze the image. Please try again.";

/** 75.4 -> "1:15" */
function formatClock(sec: number) {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const prettyIntent = (i: string) =>
  i.replace(/^road_hazard_/, "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

function uploadUrl(u?: string) {
  if (!u) return "";
  const v = u.replace(/\\/g, "/").replace(/^\.?\//, "");
  if (/^https?:\/\//i.test(v)) return v;
  // upload names keep the user's file name (spaces, #, ?): encode each path segment
  return "/" + v.split("/").map(encodeURIComponent).join("/");
}

function formatMB(bytes: number) {
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

async function readErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
  } catch {
    // not JSON
  }
  return ANALYSIS_FAILED_MESSAGE;
}

/**
 * Message shown when an analysis request fails. Network/server failures get the generic
 * "try again" message; a specific reason from the backend (e.g. file too large) is shown as-is.
 */
function analysisErrorMessage(err: unknown): string {
  if (err instanceof BackendOfflineError) return ANALYSIS_FAILED_MESSAGE;
  const msg = err instanceof Error ? err.message : "";
  if (!msg || /fetch|network|load failed|server error|failed \(|could not reach|internal|unexpected/i.test(msg)) {
    return ANALYSIS_FAILED_MESSAGE;
  }
  return msg;
}

const HAZARD_TYPES = [
  "Pothole",
  "Garbage / Dumping",
  "Flooding",
  "Open Manhole",
  "Pipeline Burst",
  "Fire / Hazard",
  "Traffic Obstruction",
];

const cardClass = "bg-white border border-slate-200 rounded-xl p-4 md:p-5 shadow-sm";
const buttonClass =
  "inline-flex items-center justify-center gap-2 min-h-11 px-5 rounded-lg text-sm font-semibold transition-colors disabled:opacity-60 disabled:cursor-not-allowed";
const primaryClass = `${buttonClass} bg-blue-700 hover:bg-blue-800 text-white`;
const secondaryClass = `${buttonClass} bg-white hover:bg-blue-50 border border-blue-200 text-blue-700`;
const fieldClass =
  "mt-1.5 w-full h-11 px-3 text-base md:text-sm font-normal rounded-lg border border-slate-300 bg-white focus:outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600";

/** Scan line over a photo. The parent must be positioned and hide its overflow. */
function ScanSweep() {
  return (
    <div aria-hidden className="absolute inset-0 pointer-events-none">
      <div className="scan-sweep absolute inset-0 border-b-2 border-sky-300 bg-linear-to-t from-sky-400/45 to-transparent to-35%" />
    </div>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="p-3 rounded-lg border border-slate-200">
      <dt className="text-xs text-slate-600">{label}</dt>
      <dd className="mt-0.5 text-sm font-semibold text-slate-900 break-words">{children}</dd>
    </div>
  );
}

export default function MediaOnlyUpload() {
  const { addBackendCase, setSelectedCase, addToast } = useApp();

  // File & Upload States
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  // Optional Meta
  const [selectedWard, setSelectedWard] = useState<string>(PUNE_PMC_WARDS[0]);
  const [latitude, setLatitude] = useState<number>(18.5204);
  const [longitude, setLongitude] = useState<number>(73.8567);
  const [notifyPreference] = useState<string>("none");

  // Analysis Lifecycle
  const [isScanning, setIsScanning] = useState(false);
  const [analyzedCase, setAnalyzedCase] = useState<CivicCase | null>(null);
  const [rawAiResponse, setRawAiResponse] = useState<any>(null);
  // Live video progress (GET /cases/video-progress/{id}) while the upload request is still running
  const [videoProgress, setVideoProgress] = useState<{
    status?: string;
    done?: number;
    planned?: number;
    duration_s?: number | null;
    elapsed_s?: number;
    sightings?: { t: number; intents: string[]; image_url?: string; boxes?: any[] }[];
  } | null>(null);
  // Real AI severity from the backend (dynamic 1-10); falls back to the priority bucket only if missing
  const aiSeverity: number = (() => {
    const s = Number(rawAiResponse?.ai_severity ?? rawAiResponse?.priority);
    if (Number.isFinite(s) && s > 0) return Math.min(10, Math.round(s));
    const p = analyzedCase?.priority;
    return p === "Emergency" ? 9 : p === "High" ? 7 : p === "Medium" ? 5 : 3;
  })();
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [usedPreset, setUsedPreset] = useState<string | null>(null);

  // Batch (Up to 10 Images) Alert Analysis States
  const [batchFiles, setBatchFiles] = useState<File[]>([]);
  const [batchPreviews, setBatchPreviews] = useState<string[]>([]);
  const [batchResult, setBatchResult] = useState<{
    total_images: number;
    alerts_detected: number;
    emergency_count: number;
    review_count?: number;
    safe_count: number;
    departments_flagged: string[];
    results: Array<{
      index: number;
      filename: string;
      has_hazard: boolean;
      is_emergency: boolean;
      review_status?: string;
      alert_title: string;
      description: string;
      department: string;
      secondary_departments: string[];
      multi_hazard: boolean;
      intent: string;
      severity: number;
      priority: string;
      confidence: number;
      tags: string[];
      bounding_boxes?: unknown[];
    }>;
  } | null>(null);
  // Boxes for the current single-image result. Gated on analyzedCase, which every new
  // selection/scan clears, so boxes from a previous photo never land on a new one.
  const isVideoFile = !!selectedFile?.type?.startsWith("video/");
  // Video results: the backend saves the frame with the strongest evidence as "<video>_keyframe.jpg";
  // the boxes it returns belong to that frame, so they are drawn on the key frame (never on the video).
  const keyFrameUrl: string | null = (() => {
    if (!analyzedCase || !isVideoFile) return null;
    const att = (rawAiResponse?.attachments || []).find(
      (a: { file_url?: string; media_type?: string }) =>
        a?.media_type === "image" && /_keyframe\.jpg$/i.test(String(a?.file_url || ""))
    );
    return att ? uploadUrl(String(att.file_url)) : null;
  })();
  const videoAnalysis: (VideoReportData & {
    votes?: Record<string, number>;
    key_frame_s?: number;
    required_agreement?: number;
  }) | null = analyzedCase && isVideoFile ? rawAiResponse?.video_analysis ?? null : null;
  const resultImageUrl = isVideoFile ? keyFrameUrl : previewUrl;
  const videoSummaryText = videoAnalysis
    ? "Video analysed: " +
      String(videoAnalysis.frames_analyzed ?? 0) +
      " frames" +
      (videoAnalysis.duration_s ? " from " + String(videoAnalysis.duration_s) + "s" : "") +
      (keyFrameUrl && typeof videoAnalysis.key_frame_s === "number"
        ? " · key frame shown at " + String(videoAnalysis.key_frame_s) + "s"
        : "")
    : "";
  const detectionBoxes =
    analyzedCase && resultImageUrl ? normalizeBoxes(rawAiResponse?.bounding_boxes) : [];
  const aiIntent: string = rawAiResponse?.ai_intent || rawAiResponse?.intent || "";
  const showSceneLevelNote =
    !!analyzedCase &&
    !isScanning &&
    (!isVideoFile || !!keyFrameUrl) &&
    !!previewUrl &&
    batchPreviews.length === 0 &&
    !!rawAiResponse &&
    detectionBoxes.length === 0 &&
    !!aiIntent &&
    !/no_civic_hazard|safe|normal/i.test(aiIntent);

  const isSafeResult =
    /no_civic_hazard|no_hazard/i.test(aiIntent) ||
    String(analyzedCase?.department) === "Not Assigned";

  const [filingBatchIndex, setFilingBatchIndex] = useState<number | null>(null);
  const [filedBatchCases, setFiledBatchCases] = useState<Record<number, string>>({});

  const fileInputRef = useRef<HTMLInputElement>(null);
  const demoRequestRef = useRef(0);
  const uploadCardRef = useRef<HTMLDivElement>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  // Phones stack the result under the form, so bring it into view when a scan finishes
  useEffect(() => {
    if ((analyzedCase || batchResult) && window.innerWidth < 768) {
      resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [analyzedCase, batchResult]);

  // Handle single or multi-image selection (up to 10 images)
  const handleFilesSelected = (fileList: FileList | File[]) => {
    const incoming = Array.from(fileList);
    if (incoming.length === 0) return;

    const oversized = incoming.filter((f) => f.size > uploadLimit(f));
    if (oversized.length > 0) {
      setErrorMessage(
        oversized.length === 1
          ? `"${oversized[0].name}" is ${formatMB(oversized[0].size)}. Photos must be 9 MB or smaller.`
          : `${oversized.length} photos are larger than 9 MB. Photos must be 9 MB or smaller.`
      );
      return;
    }

    if (incoming.length === 1 && batchFiles.length === 0) {
      const file = incoming[0];
      if (!file.type.startsWith("image/") && !file.type.startsWith("video/")) {
        setErrorMessage("Please select a valid image (.jpg, .png, .webp) or video (.mp4) file.");
        return;
      }
      setErrorMessage(null);
      setUsedPreset(null);
      setAnalyzedCase(null);
      setBatchResult(null);
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
      return;
    }

    const combined = [...batchFiles, ...(selectedFile ? [selectedFile] : []), ...incoming].filter(
      (f, idx, arr) =>
        f.type.startsWith("image/") &&
        arr.findIndex((other) => other.name === f.name && other.size === f.size) === idx
    );

    if (combined.length === 0) {
      setErrorMessage("Batch alert scan supports image files (.jpg, .png, .webp) up to 10 photos.");
      return;
    }
    if (combined.length > 10) {
      setErrorMessage("Maximum 10 images allowed per batch alert scan. Keeping first 10 images.");
    } else {
      setErrorMessage(null);
    }

    const capped = combined.slice(0, 10);
    setSelectedFile(null);
    setPreviewUrl(null);
    setUsedPreset(null);
    setAnalyzedCase(null);
    setBatchResult(null);
    setFiledBatchCases({});
    setBatchFiles(capped);
    setBatchPreviews(capped.map((f) => URL.createObjectURL(f)));
  };

  const handleRemoveBatchFile = (index: number) => {
    const nextFiles = batchFiles.filter((_, i) => i !== index);
    const nextPreviews = batchPreviews.filter((_, i) => i !== index);
    setBatchFiles(nextFiles);
    setBatchPreviews(nextPreviews);
    setBatchResult(null);
    setFiledBatchCases({});
    if (nextFiles.length === 1) {
      setSelectedFile(nextFiles[0]);
      setPreviewUrl(nextPreviews[0]);
      setBatchFiles([]);
      setBatchPreviews([]);
    }
  };

  // Demo sample: load the bundled file as if the user had uploaded it
  const handleSelectDemo = async (item: DemoItem) => {
    const request = ++demoRequestRef.current;
    setErrorMessage(null);
    try {
      const response = await fetch(item.url);
      if (!response.ok) throw new Error(`Demo file missing (${response.status})`);
      const file = new File([await response.blob()], item.name, { type: item.type });
      if (request !== demoRequestRef.current) return; // another sample was clicked meanwhile
      setAnalyzedCase(null);
      setRawAiResponse(null);
      setBatchFiles([]);
      setBatchPreviews([]);
      setBatchResult(null);
      setFiledBatchCases({});
      setUsedPreset(item.name);
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
      // A new test location each time (about 4 km around the default point), so a repeated demo is not filed as a duplicate
      const near = (centre: number) => Number((centre + (Math.random() - 0.5) * 0.08).toFixed(4));
      setLatitude(near(18.5204));
      setLongitude(near(73.8567));
      // Phones show the samples under the form, so bring the loaded photo back into view
      if (window.innerWidth < 1024) uploadCardRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch {
      if (request === demoRequestRef.current) setErrorMessage("Could not load the demo sample. Please upload your own photo.");
    }
  };

  // Get current device GPS
  const handleDetectGPS = () => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setLatitude(Number(pos.coords.latitude.toFixed(6)));
          setLongitude(Number(pos.coords.longitude.toFixed(6)));
          addToast("GPS Acquired", `Coordinates locked: ${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`, "info");
        },
        () => {
          setErrorMessage("Could not get your location. Allow location access, or enter it yourself.");
        }
      );
    }
  };

  // Clear current upload
  const handleClear = () => {
    setSelectedFile(null);
    setPreviewUrl(null);
    setAnalyzedCase(null);
    setRawAiResponse(null);
    setBatchFiles([]);
    setBatchPreviews([]);
    setBatchResult(null);
    setFiledBatchCases({});
    setErrorMessage(null);
    setUsedPreset(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  // Batch Analysis: Calls POST /api/v1/cases/analyze-batch (up to 10 images)
  const handleAnalyzeBatch = async () => {
    if (batchFiles.length === 0) return;

    setIsScanning(true);
    setErrorMessage(null);
    setAnalyzedCase(null);
    setBatchResult(null);

    try {
      const formData = new FormData();
      batchFiles.forEach((f) => formData.append("files", f));

      let data: any = null;
      try {
        const res = await fetch("/api/backend/cases/analyze-batch", { method: "POST", body: formData });
        if (res.ok) data = await res.json();
        else if (res.status < 500) throw new Error(await readErrorDetail(res));
      } catch (e) {
        if (e instanceof Error && e.message && !/fetch|network|load failed/i.test(e.message)) throw e;
        // Proxy unreachable
      }

      if (!data && canUseLocalhostFallback()) {
        const directRes = await fetch("http://localhost:8001/api/v1/cases/analyze-batch", {
          method: "POST",
          body: formData,
        });
        if (!directRes.ok) {
          throw new Error(directRes.status < 500 ? await readErrorDetail(directRes) : "Batch scan failed (" + directRes.status + ")");
        }
        data = await directRes.json();
      }
      if (!data) {
        throw new Error("Could not reach backend batch alert endpoint (/api/v1/cases/analyze-batch).");
      }

      setBatchResult(data);
      addToast(
        "Batch Alert Scan Complete",
        `Scanned ${data.total_images} images: ${data.alerts_detected} alert(s), ${data.safe_count} safe.`,
        data.alerts_detected > 0 ? "info" : "success"
      );
      // Register every image with a hazard as a case (like a single upload), one after another,
      // so it appears in Complaints & Departments and the department inbox is emailed.
      const hazardItems = (data.results || []).filter((r: { has_hazard?: boolean }) => r.has_hazard);
      for (const item of hazardItems) {
        await handleRegisterBatchItem(item.index);
      }
    } catch (err: any) {
      console.error("Batch scan failed:", err);
      setErrorMessage(analysisErrorMessage(err));
    } finally {
      setIsScanning(false);
    }
  };

  // Optional 1-click ticket filing for any confirmed alert in batch results
  const handleRegisterBatchItem = async (index: number) => {
    const file = batchFiles[index];
    if (!file) return;
    setFilingBatchIndex(index);
    try {
      const formData = new FormData();
      formData.append("file", file);
      if (selectedWard) formData.append("ward", selectedWard);
      if (latitude) formData.append("latitude", String(latitude));
      if (longitude) formData.append("longitude", String(longitude));
      formData.append("notify_me_via", notifyPreference);

      const backendData = await submitCaseFormData("/cases/media-only", formData);
      const saved = addBackendCase(backendData);
      setFiledBatchCases((prev) => ({ ...prev, [index]: saved.id }));
      addToast("Alert Filed as Case", `Registered ${saved.id} (${saved.department})`, "success");
    } catch (err: any) {
      console.error("Filing batch alert failed:", err);
      setErrorMessage(analysisErrorMessage(err));
    } finally {
      setFilingBatchIndex(null);
    }
  };

  // Core Submission: Calls POST /api/v1/cases/media-only
  const handleAnalyzeAndSubmit = async () => {
    if (!selectedFile) {
      setErrorMessage("Please upload or choose a photo before running AI Vision.");
      return;
    }

    setIsScanning(true);
    setErrorMessage(null);
    setAnalyzedCase(null);

    const isVideoUpload = selectedFile.type.startsWith("video/");
    setVideoProgress(null);
    let progressTimer: ReturnType<typeof setInterval> | null = null;
    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      if (selectedWard) formData.append("ward", selectedWard);
      if (latitude) formData.append("latitude", String(latitude));
      if (longitude) formData.append("longitude", String(longitude));
      formData.append("notify_me_via", notifyPreference);

      if (isVideoUpload) {
        const progressId =
          typeof crypto !== "undefined" && "randomUUID" in crypto
            ? crypto.randomUUID()
            : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
        formData.append("progress_id", progressId);
        // Older backends ignore progress_id and return 404 here: polling then just shows nothing.
        progressTimer = setInterval(async () => {
          try {
            const r = await fetch(`/api/backend/cases/video-progress/${encodeURIComponent(progressId)}`, { cache: "no-store" });
            if (!r.ok) return;
            const d = await r.json();
            if (d && d.status && d.status !== "waiting") setVideoProgress(d);
          } catch {
            /* keep polling */
          }
        }, 1500);
      }

      // No offline queue and no local simulation: a result is only ever shown when the backend analysed the photo.
      const backendData = await submitCaseFormData("/cases/media-only", formData);
      if (progressTimer) clearInterval(progressTimer);


      setRawAiResponse(backendData);
      const savedCase = addBackendCase(backendData);
      setAnalyzedCase(savedCase);
      if (/no_civic_hazard|no_hazard/i.test(String(backendData?.ai_intent))) addToast("No hazard found", "The AI found no civic hazard.", "info");
      else if (backendData?.status === "duplicate") addToast("Already reported nearby", savedCase.title, "info");
      else addToast("Complaint registered", `${savedCase.title}, ${savedCase.department}`, "success");
    } catch (err: any) {
      console.error("AI Vision submission failed:", err);
      setErrorMessage(analysisErrorMessage(err));
    } finally {
      if (progressTimer) clearInterval(progressTimer);
      setVideoProgress(null);
      setIsScanning(false);
    }
  };

  const isBatch = batchFiles.length > 0;
  const hasMedia = !!selectedFile || isBatch;
  const hasResult = !isScanning && (!!analyzedCase || !!batchResult);
  const isDuplicate = rawAiResponse?.status === "duplicate";
  const measure = areaOrConfidence(detectionBoxes, rawAiResponse?.ai_confidence);
  const framesDone = videoProgress?.done ?? 0;
  const framesPlanned = videoProgress?.planned ?? 0;
  const filedCount = Object.keys(filedBatchCases).length;

  return (
    <div className="space-y-3 md:space-y-5 xl:space-y-6">
      <header className="-mt-2 md:mt-0">
        <h1 className="text-[22px] md:text-[28px] leading-tight font-bold text-slate-900 tracking-tight flex items-center gap-3">
          <ScanLine className="w-7 h-7 shrink-0 text-blue-600" />
          <span className="md:hidden">AI Hazard Scanner</span>
          <span className="hidden md:inline">AI Vision Intake &amp; Rapid Hazard Scanner</span>
        </h1>
        <p className="hidden md:block text-[15px] text-slate-600 mt-2 max-w-3xl">
          Upload a photo or video of a civic hazard. The AI identifies the hazard, scores its severity, selects the
          responsible department and registers the complaint.
        </p>
      </header>

      <ScanSteps current={hasResult ? 4 : isScanning ? 2 : hasMedia ? 1 : 0} />

      {/* Phones: one column in "order". Laptops: upload | side. Wide screens: location | upload | snapshot. */}
      <div className="flex flex-col gap-3 md:gap-5 lg:grid lg:items-start lg:grid-cols-[minmax(0,1fr)_290px] lg:grid-rows-[auto_1fr] xl:grid-cols-[270px_minmax(0,1fr)_290px] xl:grid-rows-1 xl:gap-6">
        {/* Upload, result and samples */}
        <div className="contents lg:block lg:space-y-5 min-w-0 lg:col-start-1 lg:row-start-1 lg:row-span-2 xl:col-start-2 xl:row-span-1">
          <section ref={uploadCardRef} className={`${cardClass} p-3! md:p-5! order-1 scroll-mt-32 md:scroll-mt-36 xl:scroll-mt-24`}>
            <div className="flex items-center justify-between gap-3 mb-2.5 md:mb-4">
              <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                <CloudUpload className="w-5 h-5 text-blue-600" />
                <span className="md:hidden">Photo or Video</span>
                <span className="hidden md:inline">Media Evidence Upload (1 or up to 10 images)</span>
              </h2>
              {hasMedia && !isScanning && (
                <button
                  type="button"
                  onClick={handleClear}
                  className="min-h-9 px-2 -mr-2 text-sm text-slate-600 hover:text-rose-700 font-medium flex items-center gap-1"
                >
                  <X className="w-4 h-4" />
                  {isBatch ? "Clear all" : "Remove"}
                </button>
              )}
            </div>

            <input
              type="file"
              ref={fileInputRef}
              multiple
              accept="image/*,video/mp4,video/quicktime,video/webm,video/x-msvideo,video/x-matroska,video/3gpp"
              onChange={(e) => {
                if (e.target.files && e.target.files.length > 0) {
                  handleFilesSelected(e.target.files);
                }
                e.target.value = "";
              }}
              className="hidden"
            />

            {batchPreviews.length > 0 ? (
              <div className="space-y-3">
                <p className="text-sm text-slate-600">{batchFiles.length} of 10 images added</p>
                <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                  {batchPreviews.map((url, idx) => (
                    <div
                      key={idx}
                      className="relative rounded-md overflow-hidden border border-slate-200 bg-slate-900 aspect-square group"
                    >
                      <img src={url} alt={batchFiles[idx]?.name || `Image ${idx + 1}`} className="w-full h-full object-cover" />
                      {isScanning ? (
                        <ScanSweep />
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleRemoveBatchFile(idx)}
                          className="absolute top-1 right-1 bg-slate-950/80 text-white rounded-full p-0.5 hover:bg-rose-600 transition"
                          title="Remove image"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      )}
                      <div className="absolute bottom-0 inset-x-0 bg-slate-950/75 text-white text-xs font-mono px-1.5 py-0.5 truncate">
                        {idx + 1}. {batchFiles[idx]?.name}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ) : !previewUrl ? (
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragOver(true);
                }}
                onDragLeave={() => setIsDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragOver(false);
                  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                    handleFilesSelected(e.dataTransfer.files);
                  }
                }}
                className={`border-2 border-dashed rounded-xl px-3 py-4 md:px-4 md:py-10 text-center transition-colors ${
                  isDragOver ? "border-blue-700 bg-blue-100" : "border-blue-400 bg-blue-50/70"
                }`}
              >
                <span className="w-13 h-13 md:w-16 md:h-16 mx-auto rounded-2xl bg-blue-100 text-blue-700 flex items-center justify-center">
                  <ImagePlus className="w-8 h-8" />
                </span>
                <h3 className="mt-2.5 md:mt-4 text-lg md:text-[22px] leading-snug font-semibold text-slate-900">
                  <span className="md:hidden">Add a photo or video</span>
                  <span className="hidden md:inline">Drag and drop 1 photo/video or up to 10 images</span>
                </h3>
                <p className="text-sm text-slate-600 mt-1.5">
                  <span className="md:hidden">1 photo or video, or up to 10 images</span>
                  <span className="hidden md:inline">
                    One file registers one complaint. With 2 to 10 images, each hazard found is registered separately.
                  </span>
                </p>
                <div className="mt-3.5 md:mt-5 flex flex-col sm:flex-row justify-center gap-3">
                  <button type="button" onClick={() => fileInputRef.current?.click()} className={primaryClass}>
                    <Paperclip className="w-5 h-5" />
                    <span className="md:hidden">Choose from Gallery</span>
                    <span className="hidden md:inline">Browse Local Files</span>
                  </button>
                  <CameraCapture onCapture={(photo) => handleFilesSelected([photo])} className={secondaryClass}>
                    <Camera className="w-5 h-5" />
                    Take Photo with Camera
                  </CameraCapture>
                </div>
                <ul aria-label="Hazards the AI can find" className="mt-6 hidden md:flex flex-wrap justify-center gap-2">
                  {HAZARD_TYPES.map((h) => (
                    <li key={h} className="px-3 py-1 rounded-full bg-white border border-slate-300 text-xs md:text-[13px] text-slate-700">
                      {h}
                    </li>
                  ))}
                </ul>
              </div>
            ) : analyzedCase && resultImageUrl && !isScanning ? (
              <DetectionOverlay
                src={resultImageUrl}
                alt={isVideoFile ? "Video key frame with AI detections" : "Hazard photo with AI detections"}
                boxes={detectionBoxes}
                maxHeightClass="max-h-[30rem]"
              />
            ) : (
              <div className="rounded-lg overflow-hidden bg-slate-900 flex justify-center">
                <div className={`relative overflow-hidden ${isVideoFile ? "w-full" : "max-w-full"}`}>
                  {isVideoFile ? (
                    <video
                      src={previewUrl}
                      controls={!isScanning}
                      muted
                      playsInline
                      preload="metadata"
                      className="block w-full h-[clamp(9rem,calc(100svh-25rem),16rem)] md:h-96 object-contain bg-black"
                    />
                  ) : (
                    <img src={previewUrl} alt="Photo to scan" className="block max-w-full w-auto h-auto max-h-[clamp(9rem,calc(100svh-25rem),30rem)] md:max-h-[30rem]" />
                  )}
                  {isScanning && <ScanSweep />}
                </div>
              </div>
            )}

            {selectedFile && (
              <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-600 min-w-0">
                <FileImage className="w-4 h-4 shrink-0" />
                <span className="truncate">{selectedFile.name}</span>
              </p>
            )}

            {isScanning && videoProgress && (
              <div className="mt-2 rounded-md border border-blue-200 bg-blue-50 px-3 py-2 space-y-2 text-xs text-slate-700">
                {(() => {
                  const done = videoProgress.done || 0;
                  const planned = videoProgress.planned || 0;
                  const pct = planned > 0 ? Math.min(100, Math.round((done / planned) * 100)) : 0;
                  const el = videoProgress.elapsed_s || 0;
                  const eta = done > 0 && planned > done ? Math.round((el / done) * (planned - done)) : null;
                  return (
                    <>
                      <div className="flex items-center justify-between font-semibold">
                        <span>
                          Analysing video: {done}/{planned} frames ({pct}%)
                        </span>
                        <span className="font-mono text-slate-500">
                          {formatClock(el)} elapsed{eta !== null ? ` · ~${formatClock(eta)} left` : ""}
                        </span>
                      </div>
                      <div className="h-1.5 w-full rounded bg-blue-100 overflow-hidden">
                        <div className="h-full bg-blue-600 transition-all" style={{ width: `${pct}%` }} />
                      </div>
                    </>
                  );
                })()}
                {videoProgress.sightings && videoProgress.sightings.length > 0 ? (
                  <>
                    <p className="font-semibold">
                      Found so far ({videoProgress.sightings.length}) — not final until the whole video is checked:
                    </p>
                    <div className="grid grid-cols-3 sm:grid-cols-4 gap-1.5 max-h-60 overflow-y-auto pr-1">
                      {videoProgress.sightings.map((s, idx) => (
                        <figure key={idx} className="rounded border border-slate-200 overflow-hidden bg-white">
                          {s.image_url ? (
                            <DetectionOverlay
                              src={uploadUrl(s.image_url)}
                              alt={`${s.intents.map(prettyIntent).join(", ")} at ${formatClock(s.t)}`}
                              boxes={normalizeBoxes(s.boxes)}
                              compact
                              maxHeightClass="max-h-24"
                            />
                          ) : null}
                          <figcaption className="px-1 py-0.5 text-xs leading-tight">
                            {s.intents.map(prettyIntent).join(", ")} · {formatClock(s.t)}
                          </figcaption>
                        </figure>
                      ))}
                    </div>
                  </>
                ) : (
                  <p className="text-slate-500">No hazard found yet.</p>
                )}
              </div>
            )}

            {videoAnalysis && !isScanning && (
              <div className="mt-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600 space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-slate-700">
                  <Info className="w-3.5 h-3.5 shrink-0 text-blue-600" />
                  <span>{videoSummaryText}</span>
                </div>
                {videoAnalysis.votes && Object.keys(videoAnalysis.votes).length > 0 ? (
                  <ul className="flex flex-wrap gap-1.5">
                    {Object.entries(videoAnalysis.votes)
                      .sort((a, b) => b[1] - a[1])
                      .map(([intent, n]) => {
                        const confirmed = n >= (videoAnalysis.required_agreement ?? 2);
                        return (
                          <li
                            key={intent}
                            className={`px-2 py-0.5 rounded border font-mono ${
                              confirmed
                                ? "border-red-200 bg-red-50 text-red-700"
                                : "border-slate-200 bg-white text-slate-500"
                            }`}
                          >
                            {intent.replace(/_/g, " ")}: {n}/{videoAnalysis.frames_analyzed} frames
                            {confirmed ? "" : " (not confirmed)"}
                          </li>
                        );
                      })}
                  </ul>
                ) : (
                  <p>No hazard seen in any analysed frame.</p>
                )}
              </div>
            )}

            {videoAnalysis?.events && videoAnalysis.events.length > 0 && !isScanning && (
              <div className="mt-2 rounded-md border border-slate-200 bg-white px-3 py-2 space-y-2">
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className="font-semibold text-slate-700">Hazard sightings in this video:</span>
                  {Object.entries(videoAnalysis.event_counts || {})
                    .sort((a, b) => b[1] - a[1])
                    .map(([intent, c]) => (
                      <span key={intent} className="px-2 py-0.5 rounded border border-amber-200 bg-amber-50 text-amber-800 font-semibold">
                        {prettyIntent(intent)}: {c}
                      </span>
                    ))}
                </div>
                <p className="text-xs text-slate-500">
                  One sighting = consecutive frames showing the hazard. The same pothole can be counted twice if it
                  is lost for more than about a second.
                </p>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-[28rem] overflow-y-auto pr-1">
                  {(() => {
                    const seen: Record<string, number> = {};
                    return videoAnalysis.events.map((ev, idx) => {
                      seen[ev.intent] = (seen[ev.intent] || 0) + 1;
                      const label = `${prettyIntent(ev.intent)} #${seen[ev.intent]}`;
                      return (
                        <figure key={idx} className="rounded border border-slate-200 overflow-hidden bg-slate-50">
                          {ev.image_url ? (
                            <DetectionOverlay
                              src={uploadUrl(ev.image_url)}
                              alt={`${label} at ${formatClock(ev.frame_s)}`}
                              boxes={normalizeBoxes(ev.boxes)}
                              compact
                              maxHeightClass="max-h-32"
                            />
                          ) : (
                            <div className="h-20 flex items-center justify-center text-xs text-slate-400">no image</div>
                          )}
                          <figcaption className="px-1.5 py-1 text-xs leading-tight text-slate-700">
                            <span className="font-semibold">{label}</span> · {formatClock(ev.frame_s)}
                            <span className="text-slate-500">
                              {" "}({ev.frames} frame{ev.frames === 1 ? "" : "s"}
                              {ev.confirmed === false ? ", not confirmed" : ""})
                            </span>
                          </figcaption>
                        </figure>
                      );
                    });
                  })()}
                </div>
              </div>
            )}

            {videoAnalysis && !isScanning && (
              <VideoReport
                data={videoAnalysis}
                videoName={selectedFile?.name || "video"}
                uploadUrl={uploadUrl}
                prettyIntent={prettyIntent}
                formatClock={formatClock}
              />
            )}

            {showSceneLevelNote && (
              <p className="mt-2 flex items-start gap-1.5 text-xs text-slate-500">
                <Info className="w-3.5 h-3.5 mt-px shrink-0 text-slate-400" />
                <span>
                  This result is a whole-scene classification: the model judged the entire photo, so there is no
                  specific spot to mark on the image.
                </span>
              </p>
            )}

            {hasMedia && !isScanning && !hasResult && batchFiles.length < 10 && (
              <div className="mt-2.5 md:mt-4 grid grid-cols-2 gap-3">
                <button type="button" onClick={() => fileInputRef.current?.click()} className={`${secondaryClass} px-2!`}>
                  <Paperclip className="w-4 h-4 shrink-0" />
                  {isVideoFile ? "Change file" : "Add images"}
                </button>
                <CameraCapture onCapture={(photo) => handleFilesSelected([photo])} className={`${secondaryClass} px-2!`}>
                  <Camera className="w-4 h-4 shrink-0" />
                  Take photo
                </CameraCapture>
              </div>
            )}

            {errorMessage && (
              <div role="alert" className="mt-4 p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-sm flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{errorMessage}</span>
              </div>
            )}
          </section>

          {batchResult ? (
            <section ref={resultRef} className={`${cardClass} order-2 scroll-mt-36 xl:scroll-mt-24 space-y-4`}>
              <h2 className="text-base font-semibold text-slate-900">Results for {batchResult.total_images} images</h2>
              <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 text-center">
                <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                  <span className="text-xs text-slate-500 block">Scanned</span>
                  <span className="text-base font-bold text-slate-900">{batchResult.total_images}</span>
                </div>
                <div className="p-2.5 rounded bg-amber-50 border border-amber-200">
                  <span className="text-xs text-amber-700 block">Alerts</span>
                  <span className="text-base font-bold text-amber-800">{batchResult.alerts_detected}</span>
                </div>
                <div className="p-2.5 rounded bg-rose-50 border border-rose-200">
                  <span className="text-xs text-rose-700 block">Emergency</span>
                  <span className="text-base font-bold text-rose-800">{batchResult.emergency_count}</span>
                </div>
                <div className="p-2.5 rounded bg-blue-50 border border-blue-200">
                  <span className="text-xs text-blue-700 block">Review</span>
                  <span className="text-base font-bold text-blue-800">{batchResult.review_count ?? 0}</span>
                </div>
                <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200">
                  <span className="text-xs text-emerald-700 block">Safe</span>
                  <span className="text-base font-bold text-emerald-800">{batchResult.safe_count}</span>
                </div>
              </div>

              <div className="space-y-3 max-h-[540px] overflow-y-auto pr-1">
                {batchResult.results.map((item) => (
                  <div
                    key={item.index}
                    className={`border rounded-lg p-3 flex gap-3 items-start ${
                      item.is_emergency
                        ? "border-rose-300 bg-rose-50/40"
                        : item.review_status === "needs_manual_review"
                        ? "border-blue-300 bg-blue-50/30"
                        : item.has_hazard
                        ? "border-amber-300 bg-amber-50/30"
                        : "border-slate-200 bg-slate-50/50"
                    }`}
                  >
                    {batchPreviews[item.index] &&
                      (normalizeBoxes(item.bounding_boxes).length > 0 ? (
                        <div className="w-24 shrink-0 rounded border border-slate-200 overflow-hidden">
                          <DetectionOverlay
                            src={batchPreviews[item.index]}
                            alt={item.filename}
                            boxes={normalizeBoxes(item.bounding_boxes)}
                            compact
                            maxHeightClass="max-h-24"
                          />
                        </div>
                      ) : (
                        <img
                          src={batchPreviews[item.index]}
                          alt={item.filename}
                          className="w-16 h-16 rounded object-cover border border-slate-200 shrink-0"
                        />
                      ))}
                    <div className="flex-1 min-w-0 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-slate-900 truncate">
                          {item.index + 1}. {item.alert_title}
                        </span>
                        <span
                          className={`text-xs font-bold px-2 py-0.5 rounded shrink-0 ${
                            item.is_emergency
                              ? "bg-rose-600 text-white"
                              : item.review_status === "needs_manual_review"
                              ? "bg-blue-600 text-white"
                              : item.has_hazard
                              ? "bg-amber-500 text-white"
                              : "bg-emerald-100 text-emerald-800 border border-emerald-200"
                          }`}
                        >
                          {item.is_emergency
                            ? "EMERGENCY"
                            : item.review_status === "needs_manual_review"
                            ? "REVIEW"
                            : item.has_hazard
                            ? "ALERT"
                            : "SAFE"}
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
                        <span className="font-mono text-slate-500 truncate max-w-[160px]">{item.filename}</span>
                        <span>
                          Department: <strong className="text-slate-800">{item.department}</strong>
                        </span>
                        <span>
                          Severity: <strong className="font-mono">{item.severity}/10</strong>
                        </span>
                        {item.has_hazard && (
                            <span>
                              {areaOrConfidence(normalizeBoxes(item.bounding_boxes), item.confidence).label}:{" "}
                              <strong>{areaOrConfidence(normalizeBoxes(item.bounding_boxes), item.confidence).value}</strong>
                            </span>
                          )}
                      </div>

                      <p className="text-xs text-slate-600 line-clamp-2">{item.description}</p>

                      <div className="flex items-center justify-between pt-1">
                        <div className="flex flex-wrap gap-1">
                          {item.tags.slice(0, 3).map((tag, ti) => (
                            <span
                              key={ti}
                              className="px-1.5 py-0.5 rounded text-xs font-mono bg-white border border-slate-200 text-slate-600"
                            >
                              {tag}
                            </span>
                          ))}
                        </div>

                        {item.has_hazard && (
                          filedBatchCases[item.index] ? (
                            <span className="text-xs font-mono font-semibold text-emerald-700">
                              Filed: {filedBatchCases[item.index]}
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleRegisterBatchItem(item.index)}
                              disabled={filingBatchIndex === item.index}
                              className="text-xs font-semibold text-blue-700 hover:text-blue-900 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-2 py-0.5 rounded transition shrink-0"
                            >
                              {filingBatchIndex === item.index ? "Filing..." : "Register Case"}
                            </button>
                          )
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          ) : analyzedCase && !isScanning ? (
            <section ref={resultRef} className={`${cardClass} order-2 scroll-mt-36 xl:scroll-mt-24 space-y-4 animate-fadeIn`}>
              <div>
                <p
                  className={`text-sm font-semibold flex items-center gap-1.5 ${
                    isSafeResult ? "text-slate-700" : isDuplicate ? "text-amber-800" : "text-emerald-700"
                  }`}
                >
                  {isDuplicate && !isSafeResult ? <Copy className="w-4 h-4" /> : <CheckCircle2 className="w-4 h-4" />}
                  {isSafeResult ? "No hazard found" : isDuplicate ? "Already reported nearby" : "Complaint registered"}
                </p>
                <div className="mt-1.5 flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold text-slate-900 break-words mr-1">{analyzedCase.title}</h2>
                  {!isSafeResult && (
                    <>
                      {!isDuplicate && <StatusBadge status={analyzedCase.status} />}
                      <PriorityBadge priority={analyzedCase.priority} />
                    </>
                  )}
                </div>
              </div>

              {!isSafeResult && (
                <div>
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-slate-600">Severity</span>
                    <span className="font-semibold text-slate-900">{aiSeverity} / 10</span>
                  </div>
                  <div className="mt-1.5 h-2 bg-slate-200 rounded-full overflow-hidden">
                    <div
                      style={{ width: `${aiSeverity * 10}%` }}
                      className={`h-full rounded-full ${
                        aiSeverity >= 9 ? "bg-rose-600" : aiSeverity >= 7 ? "bg-amber-500" : aiSeverity >= 4 ? "bg-blue-600" : "bg-slate-500"
                      }`}
                    />
                  </div>
                </div>
              )}

              <dl className="grid sm:grid-cols-2 gap-3">
                <Fact label="Department">
                  {isSafeResult
                    ? "Not assigned"
                    : analyzedCase.title.startsWith(`MULTI-HAZARD CIVIC ALERT: ${analyzedCase.department} & `)
                    ? analyzedCase.title.replace("MULTI-HAZARD CIVIC ALERT: ", "") // the title lists every department involved
                    : analyzedCase.department}
                </Fact>
                {!isSafeResult && (
                  <Fact label={measure.label === "Area covered" ? `Area covered in the ${isVideoFile ? "frame shown" : "photo"}` : measure.label}>
                    {measure.value}
                  </Fact>
                )}
                <Fact label="Ward">{rawAiResponse?.ward || "Not available"}</Fact>
                <Fact label="Case number">
                  <span title={analyzedCase.id}>#{analyzedCase.id.slice(0, 8).toUpperCase()}</span>
                </Fact>
              </dl>

              {analyzedCase.description && (
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">What the AI saw</h3>
                  <p className="mt-1 text-sm text-slate-700 leading-relaxed break-words">{analyzedCase.description}</p>
                </div>
              )}

              <div className="flex flex-col sm:flex-row sm:flex-wrap sm:items-start gap-3">
                <button type="button" onClick={() => setSelectedCase(analyzedCase)} className={secondaryClass}>
                  <ExternalLink className="w-4 h-4" />
                  View full details
                </button>
                <BlockchainVerify key={analyzedCase.id} caseId={analyzedCase.id} skipConfirm large />
              </div>
            </section>
          ) : null}

          <div className="order-4">
            <DemoGallery selected={usedPreset} disabled={isScanning} onSelect={handleSelectDemo} />
          </div>

          {/* Phones: the scan button sits right under the upload card; "Scan another photo" stays at the end */}
          <div className={`${hasResult ? "order-5" : "order-1 md:order-5"} flex justify-center ${hasMedia ? "sticky bottom-3 z-20" : ""}`}>
            {hasResult ? (
              <button type="button" onClick={handleClear} className={`${primaryClass} w-full md:w-auto md:px-8 min-h-12 shadow-md`}>
                <ImagePlus className="w-5 h-5" />
                Scan another photo
              </button>
            ) : (
              <button
                type="button"
                onClick={isBatch ? handleAnalyzeBatch : handleAnalyzeAndSubmit}
                disabled={!hasMedia || isScanning}
                className={`${primaryClass} w-full md:w-auto md:px-8 min-h-12 disabled:opacity-100 disabled:bg-slate-300 disabled:text-slate-700`}
              >
                {isScanning ? <RefreshCw className="w-5 h-5 animate-spin" /> : <ScanLine className="w-5 h-5" />}
                {isScanning
                  ? isBatch
                    ? `Scanning ${batchFiles.length} images...`
                    : "Scanning..."
                  : isBatch
                  ? `Scan ${batchFiles.length} images & register`
                  : "Trigger AI Vision & Register Grievance"}
              </button>
            )}
          </div>
        </div>

        {/* Location */}
        <section className={`${cardClass} order-3 lg:col-start-2 lg:row-start-2 xl:col-start-1 xl:row-start-1`}>
          <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
            <MapPin className="w-5 h-5 shrink-0 text-blue-600" />
            <span>
              Location <span className="font-normal text-slate-600">(optional)</span>
            </span>
          </h2>
          <fieldset disabled={isScanning} className="mt-4 space-y-4">
            <label className="block text-sm font-medium text-slate-800">
              Ward
              <select value={selectedWard} onChange={(e) => setSelectedWard(e.target.value)} className={fieldClass}>
                {PUNE_PMC_WARDS.map((w) => (
                  <option key={w} value={w}>
                    {w}
                  </option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-3">
              {(
                [
                  ["Latitude", latitude, setLatitude],
                  ["Longitude", longitude, setLongitude],
                ] as const
              ).map(([name, value, setValue]) => (
                <label key={name} className="block min-w-0 text-sm font-medium text-slate-800">
                  {name}
                  <input
                    type="number"
                    step="any"
                    value={value}
                    onChange={(e) => setValue(parseFloat(e.target.value) || 0)}
                    className={fieldClass}
                  />
                </label>
              ))}
            </div>
            <button type="button" onClick={handleDetectGPS} className={`${secondaryClass} w-full px-3!`}>
              <Navigation className="w-4 h-4" />
              Use Live GPS Location
            </button>
          </fieldset>
        </section>

        {/* Live state of the scan. Phones see it only while there is something to follow. */}
        <div className={`order-2 lg:col-start-2 lg:row-start-1 xl:col-start-3 ${isScanning ? "" : "hidden lg:block"}`}>
          <MediaSnapshot
            media={
              isBatch
                ? { text: `${batchFiles.length} images added`, state: "done" }
                : selectedFile
                ? { text: isVideoFile ? "Video added" : "Photo added", state: "done" }
                : { text: "Waiting for a file", state: "waiting" }
            }
            vision={
              hasResult || batchResult
                ? { text: "Scan finished", state: "done" }
                : !isScanning
                ? { text: "Not started", state: "waiting" }
                : framesPlanned > 0
                ? {
                    text: `${framesDone} of ${framesPlanned} frames checked`,
                    state: "running",
                    percent: Math.min(100, Math.round((framesDone / framesPlanned) * 100)),
                  }
                : { text: isVideoFile ? "Sending the video" : "Checking for hazards", state: "running" }
            }
            routing={
              batchResult
                ? {
                    text: `${filedCount} of ${batchResult.alerts_detected} hazards registered`,
                    state: isScanning ? "running" : "done",
                  }
                : hasResult && analyzedCase
                ? { text: isSafeResult ? "None needed" : analyzedCase.department, state: "done" }
                : { text: isScanning ? "Chosen after the scan" : "Not assigned yet", state: "waiting" }
            }
          />
        </div>
      </div>
    </div>
  );
}
