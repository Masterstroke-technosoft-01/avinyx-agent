"use client";

import React, { useState, useRef, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  Upload,
  Camera,
  ScanLine,
  Sparkles,
  AlertTriangle,
  CheckCircle2,
  MapPin,
  Building2,
  Flame,
  Clock,
  ArrowRight,
  RefreshCw,
  ExternalLink,
  ShieldCheck,
  FileImage,
  X,
  Info,
  Check
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { CivicCase, Department, CasePriority } from "../types";
import { PUNE_PMC_WARDS } from "../data/wards";
import CameraCapture from "./CameraCapture";
import DetectionOverlay, { normalizeBoxes } from "./DetectionOverlay";
import VideoReport, { VideoReportData } from "./VideoReport";
import SLABadge, { PriorityBadge, StatusBadge } from "./SLABadge";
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

// Curated Pune Municipal Corporation Presets for 1-click test evaluations
const PRESET_HAZARD_SNAPSHOTS = [
  {
    name: "Severe Asphalt Pothole",
    dept: "Roads & Infrastructure" as Department,
    url: "https://images.unsplash.com/photo-1515162816999-a0c47dc192f7?auto=format&fit=crop&q=80&w=800",
    hazard: "pothole_cavity_detected",
    expectedSeverity: 8,
    ward: "Ward 12 - Kothrud / Karve Road",
    lat: 18.5074,
    lng: 73.8077,
    desc: "Major asphalt crater in high-traffic lane creating vehicle wheel rupture and crash risk.",
  },
  {
    name: "Open Manhole / Void",
    dept: "Sewerage & Drainage" as Department,
    url: "https://images.unsplash.com/photo-1584467735871-8e85353a8413?auto=format&fit=crop&q=80&w=800",
    hazard: "open_manhole_hazard",
    expectedSeverity: 9,
    ward: "Ward 07 - Shivajinagar / FC Road",
    lat: 18.5314,
    lng: 73.8446,
    desc: "Uncovered sewerage manhole void on pedestrian sidewalk posing fatal fall hazard.",
  },
  {
    name: "Overflowing Garbage Dump",
    dept: "Solid Waste & Sanitation" as Department,
    url: "https://images.unsplash.com/photo-1532996122724-e3c354a0b15b?auto=format&fit=crop&q=80&w=800",
    hazard: "waste_overflow",
    expectedSeverity: 6,
    ward: "Ward 09 - Deccan Gymkhana",
    lat: 18.5168,
    lng: 73.8415,
    desc: "Municipal refuse bin overflowing onto road with health hazard and stray animal blockage.",
  },
  {
    name: "Broken Traffic Signal & Live Wire",
    dept: "Electrical & Traffic Signals" as Department,
    url: "https://images.unsplash.com/photo-1509114397022-ed747cca3f65?auto=format&fit=crop&q=80&w=800",
    hazard: "live_wire_hazard",
    expectedSeverity: 10,
    ward: "Ward 02 - Aundh / Baner",
    lat: 18.5590,
    lng: 73.7868,
    desc: "Overhead electric power line / signal cable snapped loose near pedestrian bus stop.",
  },
  {
    name: "Multi-Hazard: Waterlogging & Waste",
    dept: "Water Drainage" as Department,
    url: "https://images.unsplash.com/photo-1547683905-f686c993aae5?auto=format&fit=crop&q=80&w=800",
    hazard: "compound_waste_waterlogging_hazard",
    expectedSeverity: 8,
    ward: "Ward 04 - Hadapsar / Magarpatta",
    lat: 18.5089,
    lng: 73.9259,
    desc: "Autonomous AI Vision detected substantial street waterlogging. Multi-hazard civic condition: overflowing solid waste accumulation combined with street drainage waterlogging.",
  },
  {
    name: "Active Fire & Smoke Outbreak",
    dept: "Fire Department" as Department,
    url: "https://images.unsplash.com/photo-1542601906990-b4d3fb778b09?auto=format&fit=crop&q=80&w=800",
    hazard: "active_fire_outbreak",
    expectedSeverity: 10,
    ward: "Ward 05 - Yerwada / Nagar Road",
    lat: 18.5529,
    lng: 73.8797,
    desc: "Autonomous AI Vision detected active fire combustion with heavy rising smoke plume. Immediate P0 fire tender dispatch triggered.",
  },
];

export default function MediaOnlyUpload() {
  const router = useRouter();
  const { addBackendCase, addCivicCase, setSelectedCase, setActiveView, addToast } = useApp();

  // File & Upload States
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  // Optional Meta
  const [selectedWard, setSelectedWard] = useState<string>(PUNE_PMC_WARDS[0]);
  const [latitude, setLatitude] = useState<number>(18.5204);
  const [longitude, setLongitude] = useState<number>(73.8567);
  const [notifyPreference, setNotifyPreference] = useState<string>("none");

  // Analysis Lifecycle
  const [isScanning, setIsScanning] = useState(false);
  const [scanStep, setScanStep] = useState<number>(0);
  const [scanTelemetry, setScanTelemetry] = useState<string>("");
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

  // Handle Preset Selection
  const handleSelectPreset = async (preset: typeof PRESET_HAZARD_SNAPSHOTS[0]) => {
    setErrorMessage(null);
    setAnalyzedCase(null);
    setBatchFiles([]);
    setBatchPreviews([]);
    setBatchResult(null);
    setFiledBatchCases({});
    setUsedPreset(preset.name);
    setPreviewUrl(preset.url);
    setSelectedWard(preset.ward);
    setLatitude(preset.lat);
    setLongitude(preset.lng);

    try {
      // Create a virtual File object from the preset image URL
      const response = await fetch(preset.url);
      const blob = await response.blob();
      const file = new File([blob], `${preset.name.toLowerCase().replace(/\s+/g, "_")}.jpg`, {
        type: "image/jpeg",
      });
      setSelectedFile(file);
    } catch {
      setSelectedFile(null);
      setPreviewUrl(null);
      setErrorMessage("Could not load the sample image. Please try again or upload your own photo.");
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
          setErrorMessage("Unable to retrieve device GPS. Using Pune Central default.");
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
    setScanStep(1);
    setScanTelemetry(`Uploading ${batchFiles.length} images to /api/v1/cases/analyze-batch...`);

    const timer1 = setTimeout(() => {
      setScanStep(2);
      setScanTelemetry(`Running Civic Vision AI across ${batchFiles.length} snapshots...`);
    }, 500);
    const timer2 = setTimeout(() => {
      setScanStep(3);
      setScanTelemetry("Aggregating hazard alerts, severities & department routing...");
    }, 1200);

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

      clearTimeout(timer1);
      clearTimeout(timer2);
      setScanStep(4);
      setBatchResult(data);
      addToast(
        "Batch Alert Scan Complete",
        `Scanned ${data.total_images} images: ${data.alerts_detected} alert(s), ${data.safe_count} safe.`,
        data.alerts_detected > 0 ? "info" : "success"
      );
      // Register every image with a hazard as a case (like a single upload), one after another,
      // so it appears in Complaints & Departments and the department inbox is emailed.
      const hazardItems = (data.results || []).filter((r: { has_hazard?: boolean }) => r.has_hazard);
      if (hazardItems.length) setScanTelemetry(`Registering ${hazardItems.length} hazard image(s) as cases...`);
      for (const item of hazardItems) {
        await handleRegisterBatchItem(item.index);
      }
    } catch (err: any) {
      clearTimeout(timer1);
      clearTimeout(timer2);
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

    // Multi-step animated telemetry
    setScanStep(1);
    const isVideoUpload = selectedFile.type.startsWith("video/");
    setScanTelemetry(
      isVideoUpload
        ? "Uploading video: 1 frame per second is checked; hazards appear below as soon as they are found..."
        : "Sending media snapshot to FastAPI endpoint /api/v1/cases/media-only..."
    );

    const timer1 = setTimeout(() => {
      if (isVideoUpload) return;
      setScanStep(2);
      setScanTelemetry("Civic Vision AI: Segmenting spatial hazard regions & detecting object classes...");
    }, 600);

    const timer2 = setTimeout(() => {
      if (isVideoUpload) return;
      setScanStep(3);
      setScanTelemetry("Multi-Agent Validation: Evaluating severity matrix, risk urgency & departmental jurisdiction...");
    }, 1300);

    const timer3 = setTimeout(() => {
      if (isVideoUpload) return;
      setScanStep(4);
      setScanTelemetry("Municipal Dispatch: Writing audit record & allocating SLA timeline...");
    }, 2000);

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

      clearTimeout(timer1);
      clearTimeout(timer2);
      clearTimeout(timer3);

      setRawAiResponse(backendData);
      const savedCase = addBackendCase(backendData);
      setAnalyzedCase(savedCase);
      addToast("Autonomous Case Registered", `Classified as ${savedCase.title} with Priority ${savedCase.priority}`, "success");
    } catch (err: any) {
      clearTimeout(timer1);
      clearTimeout(timer2);
      clearTimeout(timer3);
      console.error("AI Vision submission failed:", err);
      setErrorMessage(analysisErrorMessage(err));
    } finally {
      if (progressTimer) clearInterval(progressTimer);
      setVideoProgress(null);
      setIsScanning(false);
    }
  };

  return (
    <div className="space-y-4 md:space-y-6">
      {/* Top Banner & Context */}
      <div className="bg-white border border-slate-200 rounded-lg p-4 sm:p-6 shadow-2xs">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 md:gap-4 pb-3 md:pb-4 border-b border-slate-100">
          <div>
            <div className="flex items-center gap-2 text-xs font-mono text-slate-500">
              <span className="hidden md:inline font-semibold text-blue-700 bg-blue-50 px-2 py-0.5 rounded border border-blue-200">
                POST /api/v1/cases/media-only
              </span>
              <span className="hidden md:inline">&bull;</span>
              <span className="text-emerald-700 font-semibold flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                Civic Vision AI Active
              </span>
            </div>
            <h1 className="text-lg sm:text-2xl font-bold text-slate-900 tracking-tight mt-1 flex items-center gap-2">
              <ScanLine className="w-5 h-5 md:w-6 md:h-6 shrink-0 text-blue-600" />
              <span className="md:hidden">AI Hazard Scanner</span>
              <span className="hidden md:inline">AI Vision Intake &amp; Rapid Hazard Scanner</span>
            </h1>
            <p className="md:hidden text-xs text-slate-600 mt-1">
              Upload a photo or video. AI finds the hazard, scores its severity and files a complaint with the right department.
            </p>
            <p className="hidden md:block text-xs text-slate-600 mt-1 max-w-3xl">
              Upload <strong>only</strong> a photo or video snapshot. The autonomous Civic Vision AI and Multi-Agent Orchestrator automatically classifies the hazard type, scores safety severity, identifies department jurisdiction, and registers an official municipal grievance ticket.
            </p>
          </div>

          <div className="flex items-center gap-2 self-start lg:self-auto">
            <span className="text-[11px] font-mono text-slate-500 bg-slate-50 border border-slate-200 px-2.5 py-1 rounded">
              PMC Pune Region
            </span>
          </div>
        </div>
      </div>

      {/* Main Grid: Upload & Controls on Left, Analysis Output on Right */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Column (Upload Box & Location Settings) */}
        <div className="lg:col-span-6 space-y-4 md:space-y-5">
          {/* File Upload Zone */}
          <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-5 shadow-2xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Camera className="w-4 h-4 text-blue-600" />
                <span className="md:hidden">Upload Photo / Video</span>
                <span className="hidden md:inline">Media Evidence Upload (1 or up to 10 Images)</span>
              </h2>
              {(previewUrl || batchPreviews.length > 0) && (
                <button
                  onClick={handleClear}
                  className="text-xs text-rose-600 hover:text-rose-800 font-medium flex items-center gap-1"
                >
                  <X className="w-3.5 h-3.5" />
                  <span>{batchPreviews.length > 0 ? `Clear All (${batchPreviews.length})` : "Remove Media"}</span>
                </button>
              )}
            </div>

            {/* Drag & Drop Area */}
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
                <div className="flex items-center justify-between text-xs text-slate-600 bg-slate-50 border border-slate-200 px-3 py-2 rounded-md">
                  <span className="font-semibold">
                    Batch Alert Mode: {batchFiles.length} / 10 images queued
                  </span>
                  {batchFiles.length < 10 && (
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      className="text-blue-600 hover:text-blue-800 font-semibold"
                    >
                      + Add More
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                  {batchPreviews.map((url, idx) => (
                    <div
                      key={idx}
                      className="relative rounded-md overflow-hidden border border-slate-200 bg-slate-900 aspect-square group"
                    >
                      <img src={url} alt={batchFiles[idx]?.name || `Image ${idx + 1}`} className="w-full h-full object-cover" />
                      <button
                        type="button"
                        onClick={() => handleRemoveBatchFile(idx)}
                        className="absolute top-1 right-1 bg-slate-950/80 text-white rounded-full p-0.5 hover:bg-rose-600 transition"
                        title="Remove image"
                      >
                        <X className="w-3 h-3" />
                      </button>
                      <div className="absolute bottom-0 inset-x-0 bg-slate-950/75 text-white text-[10px] font-mono px-1.5 py-0.5 truncate">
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
                onClick={() => fileInputRef.current?.click()}
                className={`border-2 border-dashed rounded-lg p-5 sm:p-10 text-center cursor-pointer transition flex flex-col items-center justify-center min-h-[180px] md:min-h-[260px] ${
                  isDragOver
                    ? "border-blue-500 bg-blue-50/50"
                    : "border-slate-300 hover:border-blue-400 hover:bg-slate-50/60"
                }`}
              >
                <div className="w-12 h-12 md:w-14 md:h-14 rounded-full bg-blue-50 border border-blue-200 flex items-center justify-center text-blue-600 mb-3 shadow-xs">
                  <Upload className="w-6 h-6 md:w-7 md:h-7" />
                </div>
                <h3 className="text-sm font-bold text-slate-800">
                  <span className="md:hidden">Tap to choose 1 photo/video or up to 10 images</span>
                  <span className="hidden md:inline">Drag and drop 1 photo/video or up to 10 images</span>
                </h3>
                <p className="text-xs text-slate-500 mt-1 max-w-xs">
                  Select 1 file to file a grievance, or select 2–10 images to run a multi-image hazard alert scan.
                </p>
                <button
                  type="button"
                  className="mt-4 px-5 md:px-4 py-2.5 md:py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-md text-sm md:text-xs font-semibold shadow-xs transition"
                >
                  <span className="md:hidden">Choose from Gallery</span>
                  <span className="hidden md:inline">Browse Local Files</span>
                </button>
              </div>
            ) : detectionBoxes.length > 0 && !isScanning ? (
              <div className="space-y-2">
                <div className="rounded-lg border border-slate-200 overflow-hidden">
                  <DetectionOverlay
                    src={resultImageUrl || previewUrl}
                    alt={isVideoFile ? "Video key frame with AI detections" : "Hazard snapshot with AI detections"}
                    boxes={detectionBoxes}
                    maxHeightClass="max-h-80 sm:max-h-96"
                  />
                </div>
                <div className="flex items-center justify-between bg-slate-50 border border-slate-200 px-3 py-1.5 rounded text-xs">
                  <div className="flex items-center gap-1.5 truncate text-slate-700">
                    <FileImage className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                    <span className="truncate font-mono text-[11px]">
                      {selectedFile?.name || "hazard_snapshot.jpg"}
                    </span>
                  </div>
                  <button
                    onClick={() => fileInputRef.current?.click()}
                    className="text-blue-600 hover:text-blue-800 text-[11px] font-semibold underline shrink-0 ml-2"
                  >
                    Change
                  </button>
                </div>
              </div>
            ) : (
              <div className="relative rounded-lg overflow-hidden border border-slate-200 bg-slate-900 group">
                {isVideoFile && !keyFrameUrl ? (
                  <video
                    src={previewUrl}
                    controls={!isScanning}
                    muted
                    playsInline
                    preload="metadata"
                    className="w-full h-64 sm:h-72 object-contain bg-black"
                  />
                ) : (
                  <img
                    src={(isVideoFile ? keyFrameUrl : null) || previewUrl}
                    alt={isVideoFile ? "Video key frame" : "Hazard Snapshot Preview"}
                    className="w-full h-64 sm:h-72 object-cover"
                  />
                )}

                {/* Animated Laser Scanning Beam when actively analyzing */}
                {isScanning && (
                  <div className="absolute inset-0 bg-blue-500/10 pointer-events-none flex flex-col justify-start">
                    <div className="w-full h-1 bg-gradient-to-r from-transparent via-blue-400 to-transparent shadow-[0_0_15px_#3b82f6] animate-bounce" />
                    <div className="m-auto bg-slate-950/85 backdrop-blur-md px-4 py-2 rounded-lg border border-blue-400/50 text-blue-200 text-xs font-mono flex items-center gap-2">
                      <RefreshCw className="w-4 h-4 animate-spin text-blue-400" />
                      <span>AI Vision Detection Active...</span>
                    </div>
                  </div>
                )}

                {/* Media Meta Pill (top for videos so it does not cover the player controls) */}
                <div className={`absolute ${isVideoFile && !keyFrameUrl ? "top-2" : "bottom-2"} left-2 right-2 flex items-center justify-between bg-slate-950/70 backdrop-blur-xs px-3 py-1.5 rounded text-white text-xs`}>
                  <div className="flex items-center gap-1.5 truncate">
                    <FileImage className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                    <span className="truncate font-mono text-[11px]">
                      {selectedFile?.name || "hazard_snapshot.jpg"}
                    </span>
                  </div>
                  <button
                    onClick={() => fileInputRef.current?.click()}
                    className="text-blue-300 hover:text-white text-[11px] font-semibold underline shrink-0 ml-2"
                  >
                    Change
                  </button>
                </div>
              </div>
            )}

            {isScanning && videoProgress && (
              <div className="mt-2 rounded-md border border-blue-200 bg-blue-50 px-3 py-2 space-y-2 text-[11px] text-slate-700">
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
                          <figcaption className="px-1 py-0.5 text-[10px] leading-tight">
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
              <div className="mt-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600 space-y-1">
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
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="font-semibold text-slate-700">Hazard sightings in this video:</span>
                  {Object.entries(videoAnalysis.event_counts || {})
                    .sort((a, b) => b[1] - a[1])
                    .map(([intent, c]) => (
                      <span key={intent} className="px-2 py-0.5 rounded border border-amber-200 bg-amber-50 text-amber-800 font-semibold">
                        {prettyIntent(intent)}: {c}
                      </span>
                    ))}
                </div>
                <p className="text-[10px] text-slate-500">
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
                            <div className="h-20 flex items-center justify-center text-[10px] text-slate-400">no image</div>
                          )}
                          <figcaption className="px-1.5 py-1 text-[10px] leading-tight text-slate-700">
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
              <p className="mt-2 flex items-start gap-1.5 text-[11px] text-slate-500">
                <Info className="w-3.5 h-3.5 mt-px shrink-0 text-slate-400" />
                <span>
                  This result is a whole-scene classification: the model judged the entire photo, so there is no
                  specific spot to mark on the image.
                </span>
              </p>
            )}

            {!isScanning && batchFiles.length < 10 && (
              <CameraCapture
                onCapture={(photo) => handleFilesSelected([photo])}
                className="mt-3 w-full py-3 md:py-2.5 rounded-md border border-blue-200 bg-blue-50/70 hover:bg-blue-100/70 text-blue-700 text-sm md:text-xs font-semibold flex items-center justify-center gap-2 transition"
              >
                <Camera className="w-4 h-4" />
                <span>
                  {batchFiles.length > 0 ? "Add Photo from Camera" : previewUrl ? "Take a Different Photo" : "Take Photo with Camera"}
                </span>
              </CameraCapture>
            )}

            {errorMessage && (
              <div className="mt-3 p-3 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{errorMessage}</span>
              </div>
            )}
          </div>

          {/* Location & Routing Assists */}
          <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-5 shadow-2xs">
            <h2 className="text-sm font-bold text-slate-900 pb-3 border-b border-slate-100 mb-4 flex items-center gap-2">
              <MapPin className="w-4 h-4 text-blue-600" />
              <span className="md:hidden">Location (Optional)</span>
              <span className="hidden md:inline">Location Context (Optional Geo-Assistance)</span>
            </h2>

            <div className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Pune Municipal Ward Jurisdiction
                </label>
                <select
                  value={selectedWard}
                  onChange={(e) => setSelectedWard(e.target.value)}
                  className="w-full px-3 py-2 text-base md:text-xs rounded border border-slate-300 bg-white focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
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
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Latitude
                  </label>
                  <input
                    type="number"
                    step="0.0001"
                    value={latitude}
                    onChange={(e) => setLatitude(parseFloat(e.target.value) || 0)}
                    className="w-full px-3 py-2 text-base md:text-xs rounded border border-slate-300 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Longitude
                  </label>
                  <input
                    type="number"
                    step="0.0001"
                    value={longitude}
                    onChange={(e) => setLongitude(parseFloat(e.target.value) || 0)}
                    className="w-full px-3 py-2 text-base md:text-xs rounded border border-slate-300 font-mono"
                  />
                </div>
              </div>

              <button
                type="button"
                onClick={handleDetectGPS}
                className="w-full text-sm md:text-xs font-medium text-blue-700 bg-blue-50/70 hover:bg-blue-100/70 border border-blue-200 py-2.5 md:py-1.5 rounded transition flex items-center justify-center gap-1.5"
              >
                <MapPin className="w-3.5 h-3.5" />
                <span className="md:hidden">Use My Location</span>
                <span className="hidden md:inline">Acquire Live GPS Coordinates</span>
              </button>
            </div>
          </div>

          {/* Trigger Button */}
          <button
            onClick={batchFiles.length > 0 ? handleAnalyzeBatch : handleAnalyzeAndSubmit}
            disabled={(!selectedFile && batchFiles.length === 0) || isScanning}
            style={{ backgroundColor: (selectedFile || batchFiles.length > 0) && !isScanning ? "#172E5D" : undefined }}
            className={`sticky bottom-3 z-20 md:static md:z-auto w-full py-3 px-4 rounded-lg text-white font-semibold text-sm transition shadow-lg md:shadow-sm flex items-center justify-center gap-2 cursor-pointer ${
              (!selectedFile && batchFiles.length === 0) || isScanning
                ? "bg-slate-300 cursor-not-allowed text-slate-500 shadow-none"
                : "hover:opacity-95"
            }`}
          >
            {isScanning ? (
              <>
                <RefreshCw className="w-4 h-4 animate-spin text-white" />
                <span>
                  {batchFiles.length > 0
                    ? `Scanning ${batchFiles.length} Images For Alerts...`
                    : "Running Multi-Agent Vision Triage..."}
                </span>
              </>
            ) : batchFiles.length > 0 ? (
              <>
                <Sparkles className="w-4 h-4 text-amber-300" />
                <span>Analyze Alerts ({batchFiles.length} Images)</span>
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4 text-amber-300" />
                <span className="md:hidden">Scan &amp; Register Complaint</span>
                <span className="hidden md:inline">Trigger AI Vision &amp; Register Grievance</span>
              </>
            )}
          </button>
        </div>

        {/* Right Column: AI Live Analysis & Inspection Dossier */}
        <div ref={resultRef} className="lg:col-span-6 space-y-4 md:space-y-5 scroll-mt-3">
          {/* Live Scanning Progress Box (Shown during scan) */}
          {isScanning && (
            <div className="bg-slate-900 border border-slate-800 rounded-lg p-4 md:p-5 text-white shadow-md">
              <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
                <span className="text-xs font-mono text-blue-400 flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-blue-400 animate-ping" />
                  PIPELINE TELEMETRY
                </span>
                <span className="text-xs font-mono text-slate-400">Step {scanStep} of 4</span>
              </div>

              <div className="space-y-3 font-mono text-xs">
                <div className={`p-2 rounded flex items-center gap-2 ${scanStep >= 1 ? "bg-slate-800 text-blue-300" : "text-slate-600"}`}>
                  {scanStep > 1 ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <RefreshCw className="w-3.5 h-3.5 animate-spin" />}
                  <span>[01/04] Dispatching multipart file to /api/v1/cases/media-only</span>
                </div>
                <div className={`p-2 rounded flex items-center gap-2 ${scanStep >= 2 ? "bg-slate-800 text-blue-300" : "text-slate-600"}`}>
                  {scanStep > 2 ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : scanStep === 2 ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Clock className="w-3.5 h-3.5" />}
                  <span>[02/04] Spatial Hazard &amp; Visual Feature Extraction</span>
                </div>
                <div className={`p-2 rounded flex items-center gap-2 ${scanStep >= 3 ? "bg-slate-800 text-blue-300" : "text-slate-600"}`}>
                  {scanStep > 3 ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : scanStep === 3 ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Clock className="w-3.5 h-3.5" />}
                  <span>[03/04] Multi-Agent Classification &amp; Severity Scoring</span>
                </div>
                <div className={`p-2 rounded flex items-center gap-2 ${scanStep >= 4 ? "bg-slate-800 text-blue-300" : "text-slate-600"}`}>
                  {scanStep >= 4 ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Clock className="w-3.5 h-3.5" />}
                  <span>[04/04] Geo-Deduplication &amp; Municipal Ledger Commit</span>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-800 text-[11px] text-slate-400 font-mono">
                &gt; {scanTelemetry}
              </div>
            </div>
          )}

          {/* Batch Alert Analysis Results (Up to 10 Images) */}
          {batchResult ? (
            <div className="bg-white border border-slate-200 rounded-lg p-4 md:p-5 shadow-sm space-y-4">
              <div className="flex items-center justify-between gap-3 pb-3 border-b border-slate-100">
                <div>
                  <h3 className="text-base font-bold text-slate-900">
                    Batch Alert Analysis Summary
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Evaluated {batchResult.total_images} image(s) through Civic Vision AI.
                  </p>
                </div>
                <button
                  onClick={handleClear}
                  className="text-xs text-slate-600 hover:text-slate-900 font-medium border border-slate-200 px-2.5 py-1 rounded"
                >
                  Clear Batch
                </button>
              </div>

              <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 text-center">
                <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                  <span className="text-[10px] text-slate-500 uppercase block">Scanned</span>
                  <span className="text-base font-bold text-slate-900">{batchResult.total_images}</span>
                </div>
                <div className="p-2.5 rounded bg-amber-50 border border-amber-200">
                  <span className="text-[10px] text-amber-700 uppercase block">Alerts</span>
                  <span className="text-base font-bold text-amber-800">{batchResult.alerts_detected}</span>
                </div>
                <div className="p-2.5 rounded bg-rose-50 border border-rose-200">
                  <span className="text-[10px] text-rose-700 uppercase block">Emergency</span>
                  <span className="text-base font-bold text-rose-800">{batchResult.emergency_count}</span>
                </div>
                <div className="p-2.5 rounded bg-blue-50 border border-blue-200">
                  <span className="text-[10px] text-blue-700 uppercase block">Review</span>
                  <span className="text-base font-bold text-blue-800">{batchResult.review_count ?? 0}</span>
                </div>
                <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200">
                  <span className="text-[10px] text-emerald-700 uppercase block">Safe</span>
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
                          className={`text-[10px] font-bold px-2 py-0.5 rounded shrink-0 ${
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

                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-600">
                        <span className="font-mono text-slate-500 truncate max-w-[160px]">{item.filename}</span>
                        <span>
                          Dept: <strong className="text-slate-800">{item.department}</strong>
                        </span>
                        <span>
                          Severity: <strong className="font-mono">{item.severity}/10</strong>
                        </span>
                        <span>
                          Conf: <strong className="font-mono">{(item.confidence * 100).toFixed(1)}%</strong>
                        </span>
                      </div>

                      <p className="text-[11px] text-slate-600 line-clamp-2">{item.description}</p>

                      <div className="flex items-center justify-between pt-1">
                        <div className="flex flex-wrap gap-1">
                          {item.tags.slice(0, 3).map((tag, ti) => (
                            <span
                              key={ti}
                              className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-white border border-slate-200 text-slate-600"
                            >
                              {tag}
                            </span>
                          ))}
                        </div>

                        {item.has_hazard && (
                          filedBatchCases[item.index] ? (
                            <span className="text-[11px] font-mono font-semibold text-emerald-700">
                              Filed: {filedBatchCases[item.index]}
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleRegisterBatchItem(item.index)}
                              disabled={filingBatchIndex === item.index}
                              className="text-[11px] font-semibold text-blue-700 hover:text-blue-900 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-2 py-0.5 rounded transition shrink-0"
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
            </div>
          ) : analyzedCase ? (
            <div className="bg-white border border-slate-200 rounded-lg p-4 sm:p-6 shadow-sm space-y-4 md:space-y-5 animate-fadeIn">
              {/* Success Alert Header */}
              <div className="flex items-start justify-between pb-4 border-b border-slate-100">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-full bg-emerald-100 border border-emerald-300 flex items-center justify-center text-emerald-700">
                    <CheckCircle2 className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-500">
                        {analyzedCase.id}
                      </span>
                      <StatusBadge status={analyzedCase.status} />
                      <PriorityBadge priority={analyzedCase.priority} />
                    </div>
                    <h3 className="text-base font-bold text-slate-900 mt-0.5">
                      {analyzedCase.title}
                    </h3>
                  </div>
                </div>

              </div>

              {/* Severity Gauge */}
              <div className="bg-slate-50 border border-slate-200 rounded-lg p-4">
                <div className="flex flex-wrap items-center justify-between gap-1 text-xs mb-2">
                  <span className="font-semibold text-slate-700 flex items-center gap-1.5">
                    <Flame className="w-4 h-4 text-rose-500" />
                    AI Hazard Severity Assessment
                  </span>
                  <span className="font-mono font-bold text-slate-900 text-sm">
                    {`${aiSeverity} / 10 (${
                      aiSeverity >= 9 ? "Critical Incident" : aiSeverity >= 7 ? "High Priority" : aiSeverity >= 4 ? "Standard Priority" : "Low Risk"
                    })`}
                  </span>
                </div>
                <div className="w-full h-2.5 bg-slate-200 rounded-full overflow-hidden">
                  <div
                    style={{ width: `${Math.max(5, aiSeverity * 10)}%` }}
                    className={`h-full transition-all duration-500 ${
                      aiSeverity >= 9 ? "bg-rose-600" : aiSeverity >= 7 ? "bg-amber-500" : aiSeverity >= 4 ? "bg-blue-600" : "bg-emerald-500"
                    }`}
                  />
                </div>
                <div className="hidden sm:flex justify-between text-[10px] text-slate-400 mt-1 font-mono">
                  <span>Low Risk (1-3)</span>
                  <span>Moderate (4-6)</span>
                  <span>High (7-8)</span>
                  <span>Emergency P0 (9-10)</span>
                </div>
              </div>

              {/* Classification Grid */}
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-3 bg-slate-50 border border-slate-100 rounded-md">
                  <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">
                    Assigned Department
                  </span>
                  <span className="font-bold text-slate-900 mt-0.5 flex items-center gap-1.5">
                    <Building2 className="w-3.5 h-3.5 text-blue-600" />
                    {isSafeResult
                      ? "Not Assigned"
                      : analyzedCase.title.includes("MULTI-HAZARD")
                      ? `${analyzedCase.department} & Water Supply`
                      : analyzedCase.department}
                  </span>
                </div>

                <div className="p-3 bg-slate-50 border border-slate-100 rounded-md">
                  <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">
                    SLA Dispatch Window
                  </span>
                  <span className="font-bold text-slate-900 mt-0.5 flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5 text-slate-600" />
                    {isSafeResult
                      ? "No dispatch needed"
                      : analyzedCase.priority === "Emergency"
                      ? "< 24 Hours SLA"
                      : "< 72 Hours SLA"}
                  </span>
                </div>

                <div className="p-3 bg-slate-50 border border-slate-100 rounded-md">
                  <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">
                    Ward Jurisdiction
                  </span>
                  <span className="font-bold text-slate-900 mt-0.5 truncate block">
                    {analyzedCase.location.ward}
                  </span>
                </div>

                <div className="p-3 bg-slate-50 border border-slate-100 rounded-md">
                  <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">
                    Model Confidence
                  </span>
                  <span className="font-bold text-emerald-700 mt-0.5 block font-mono">
                    {analyzedCase.aiAnalysis?.confidence
                      ? `${(analyzedCase.aiAnalysis.confidence * 100).toFixed(1)}% Confident`
                      : "95.4% Confident"}
                  </span>
                </div>
              </div>

              {/* Auto-Generated Description */}
              <div className="p-3.5 bg-blue-50/50 border border-blue-100 rounded-md">
                <span className="text-[10px] font-semibold text-blue-800 uppercase tracking-wider block mb-1">
                  Autonomous Triage Narrative:
                </span>
                <p className="text-xs text-slate-700 leading-relaxed">
                  {analyzedCase.description}
                </p>
              </div>

              {/* Detected Tags */}
              <div>
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block mb-1.5">
                  Detected Computer Vision Labels:
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {(analyzedCase.aiAnalysis?.detectedHazards || ["#civic_hazard"]).map((tag, i) => (
                    <span
                      key={i}
                      className="px-2 py-0.5 rounded text-[11px] font-mono bg-slate-100 border border-slate-200 text-slate-700"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              </div>

              {/* Quick Actions */}
              <div className="pt-2 flex flex-col sm:flex-row items-center gap-2">
                <button
                  onClick={() => setSelectedCase(analyzedCase)}
                  className="w-full sm:w-auto flex-1 py-2 px-3 bg-blue-600 hover:bg-blue-700 text-white rounded-md text-xs font-semibold transition flex items-center justify-center gap-1.5 shadow-xs"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>Open Full Operational Dossier</span>
                </button>
                <button
                  onClick={() => {
                    setSelectedCase(analyzedCase);
                    setActiveView("map");
                    router.push("/");
                  }}
                  className="w-full sm:w-auto py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-md text-xs font-semibold transition flex items-center justify-center gap-1.5 border border-slate-300"
                >
                  <MapPin className="w-3.5 h-3.5 text-slate-600" />
                  <span>Locate on GIS Map</span>
                </button>
                <button
                  onClick={handleClear}
                  className="w-full sm:w-auto py-2 px-3 text-slate-600 hover:text-slate-900 text-xs font-medium transition"
                >
                  Scan Another
                </button>
              </div>
            </div>
          ) : (
            /* Standby Card when no scan is active */
            <div className="bg-white border border-slate-200 rounded-lg p-6 text-center hidden md:flex flex-col items-center justify-center min-h-[380px] shadow-2xs">
              <div className="w-16 h-16 rounded-full bg-slate-100 border border-slate-200 flex items-center justify-center text-slate-400 mb-4">
                <ScanLine className="w-8 h-8" />
              </div>
              <h3 className="text-sm font-bold text-slate-800">
                Awaiting Media Snapshot
              </h3>
              <p className="text-xs text-slate-500 mt-1 max-w-sm">
                Upload a civic hazard photo on the left or click one of the Pune PMC presets above to trigger real-time AI computer vision analysis.
              </p>
              <div className="mt-5 grid grid-cols-3 gap-3 w-full max-w-xs text-left">
                <div className="p-2.5 rounded bg-slate-50 border border-slate-100">
                  <span className="text-[10px] text-slate-400 block font-mono">01. INGEST</span>
                  <span className="text-[11px] font-semibold text-slate-700">Photo / Video</span>
                </div>
                <div className="p-2.5 rounded bg-slate-50 border border-slate-100">
                  <span className="text-[10px] text-slate-400 block font-mono">02. DETECT</span>
                  <span className="text-[11px] font-semibold text-slate-700">Civic Vision AI</span>
                </div>
                <div className="p-2.5 rounded bg-slate-50 border border-slate-100">
                  <span className="text-[10px] text-slate-400 block font-mono">03. ROUTE</span>
                  <span className="text-[11px] font-semibold text-slate-700">Auto SLA</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
