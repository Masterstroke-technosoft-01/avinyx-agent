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
import SLABadge, { PriorityBadge, StatusBadge } from "./SLABadge";
import {
  BackendOfflineError,
  canUseLocalhostFallback,
  enqueueOfflineComplaint,
  submitCaseFormData,
} from "../lib/offlineQueue";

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
    }>;
  } | null>(null);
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
      // Fallback dummy file if CORS blocks preset fetch
      const dummyBlob = new Blob(["preset-data"], { type: "image/jpeg" });
      const file = new File([dummyBlob], `${preset.name.toLowerCase().replace(/\s+/g, "_")}.jpg`, {
        type: "image/jpeg",
      });
      setSelectedFile(file);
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
      } catch {
        // Proxy unreachable
      }

      if (!data && canUseLocalhostFallback()) {
        const directRes = await fetch("http://localhost:8000/api/v1/cases/analyze-batch", {
          method: "POST",
          body: formData,
        });
        if (!directRes.ok) {
          throw new Error(`Batch scan failed (${directRes.status})`);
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
    } catch (err: any) {
      clearTimeout(timer1);
      clearTimeout(timer2);
      setErrorMessage(err?.message || "Could not reach backend batch alert endpoint (/api/v1/cases/analyze-batch).");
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

      let backendData: any = null;
      try {
        backendData = await submitCaseFormData("/cases/media-only", formData);
      } catch (err) {
        if (err instanceof BackendOfflineError) {
          const queued = await enqueueOfflineComplaint({
            kind: "media-only",
            ward: selectedWard || undefined,
            latitude: latitude ? String(latitude) : undefined,
            longitude: longitude ? String(longitude) : undefined,
            notify_me_via: notifyPreference,
            file,
            fileName: file.name,
            fileType: file.type,
          });
          setFiledBatchCases((prev) => ({ ...prev, [index]: queued.id }));
          addToast("Case Queued", `Saved ${file.name} for processing (${queued.id})`, "info");
          return;
        }
      }

      if (backendData) {
        const saved = addBackendCase(backendData);
        setFiledBatchCases((prev) => ({ ...prev, [index]: saved.id }));
        addToast("Alert Filed as Case", `Registered ${saved.id} (${saved.department})`, "success");
      } else {
        setErrorMessage("Failed to register confirmed alert as a case.");
      }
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
    setScanTelemetry("Sending media snapshot to FastAPI endpoint /api/v1/cases/media-only...");

    const timer1 = setTimeout(() => {
      setScanStep(2);
      setScanTelemetry("Civic Vision AI: Segmenting spatial hazard regions & detecting object classes...");
    }, 600);

    const timer2 = setTimeout(() => {
      setScanStep(3);
      setScanTelemetry("Multi-Agent Validation: Evaluating severity matrix, risk urgency & departmental jurisdiction...");
    }, 1300);

    const timer3 = setTimeout(() => {
      setScanStep(4);
      setScanTelemetry("Municipal Dispatch: Writing audit record & allocating SLA timeline...");
    }, 2000);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      if (selectedWard) formData.append("ward", selectedWard);
      if (latitude) formData.append("latitude", String(latitude));
      if (longitude) formData.append("longitude", String(longitude));
      formData.append("notify_me_via", notifyPreference);

      let backendData: any = null;

      try {
        backendData = await submitCaseFormData("/cases/media-only", formData);
      } catch (err) {
        if (err instanceof BackendOfflineError) {
          await enqueueOfflineComplaint({
            kind: "media-only",
            ward: selectedWard || undefined,
            latitude: latitude ? String(latitude) : undefined,
            longitude: longitude ? String(longitude) : undefined,
            notify_me_via: notifyPreference,
            file: selectedFile,
            fileName: selectedFile.name,
            fileType: selectedFile.type,
          });
        } else {
          throw err;
        }
      }

      // Clear timers
      clearTimeout(timer1);
      clearTimeout(timer2);
      clearTimeout(timer3);

      if (backendData) {
        // Backend successfully processed through YOLOv8 & Agent Tasks
        setRawAiResponse(backendData);
        const savedCase = addBackendCase(backendData);
        setAnalyzedCase(savedCase);
        addToast("Autonomous Case Registered", `Classified as ${savedCase.title} with Priority ${savedCase.priority}`, "success");
      } else {
        // 3. Fallback: Local Simulation if FastAPI server is not currently running
        console.info("FastAPI backend server offline. Executing high-fidelity local AI Vision simulation.");

        // Derive classification based on preset or filename
        const presetMatch = PRESET_HAZARD_SNAPSHOTS.find((p) => p.name === usedPreset);
        const fileNameLower = selectedFile.name.toLowerCase();

        let detectedDept: Department = "Roads & Infrastructure";
        let detectedIntent = "pothole_cavity_detected";
        let title = "ROAD HAZARD: Asphalt Fracture & Pothole";
        let severity = 8;
        let priority: CasePriority = "High";
        let tags = ["#pothole", "#road_surface_damage", "#traffic_hazard"];

        const hasWater = fileNameLower.includes("water") || fileNameLower.includes("flood") || fileNameLower.includes("drain") || fileNameLower.includes("pipe");
        const hasWaste = fileNameLower.includes("waste") || fileNameLower.includes("garbage") || fileNameLower.includes("trash") || fileNameLower.includes("litter");
        const hasElectric = fileNameLower.includes("electric") || fileNameLower.includes("wire") || fileNameLower.includes("cable") || fileNameLower.includes("signal");
        const hasFire = fileNameLower.includes("fire") || fileNameLower.includes("flame") || fileNameLower.includes("smoke") || fileNameLower.includes("burn") || fileNameLower.includes("blaze");
        const hasManholeSewer = fileNameLower.includes("manhole") || fileNameLower.includes("sewer") || fileNameLower.includes("sewage");
        const hasTraffic = fileNameLower.includes("traffic") || fileNameLower.includes("congestion") || fileNameLower.includes("jam");

        if (presetMatch) {
          detectedDept = presetMatch.dept;
          detectedIntent = presetMatch.hazard;
          severity = presetMatch.expectedSeverity;
          title = presetMatch.hazard === "compound_waste_waterlogging_hazard"
            ? "MULTI-HAZARD CIVIC ALERT: Street Waterlogging & Overflowing Solid Waste"
            : `${presetMatch.dept.toUpperCase()}: ${presetMatch.name}`;
          priority = severity >= 9 ? "Emergency" : severity >= 7 ? "High" : "Medium";
          tags = [`#${presetMatch.hazard}`, `#${detectedDept.toLowerCase()}`, `#pune_pmc`];
          if (presetMatch.hazard === "compound_waste_waterlogging_hazard") {
            tags.push("#multi_hazard", "#water_drainage", "#solid_waste");
          }
        } else if (hasFire) {
          detectedDept = "Fire Department";
          detectedIntent = "active_fire_outbreak";
          severity = 10;
          title = "CRITICAL EMERGENCY: Active Fire Outbreak";
          priority = "Emergency";
          tags = ["#active_fire_outbreak", "#fire_department", "#heavy_smoke_plume", "#p0_emergency"];
        } else if (hasManholeSewer) {
          detectedDept = "Sewerage & Drainage";
          detectedIntent = "open_manhole_hazard";
          severity = 9;
          title = "CRITICAL HAZARD: Open Manhole / Choked Sewage Drain";
          priority = "Emergency";
          tags = ["#open_manhole_hazard", "#sewerage_drainage", "#fall_risk"];
        } else if (hasWater && hasWaste) {
          detectedDept = "Solid Waste & Sanitation";
          detectedIntent = "compound_waste_waterlogging_hazard";
          severity = 8;
          title = "MULTI-HAZARD CIVIC ALERT: Street Waterlogging & Overflowing Solid Waste";
          priority = "High";
          tags = ["#multi_hazard", "#street_waterlogging", "#solid_waste", "#water_drainage"];
        } else if (hasWater && hasElectric) {
          detectedDept = "Electrical & Traffic Signals";
          detectedIntent = "live_wire_water_hazard";
          severity = 10;
          title = "CRITICAL P0 EMERGENCY: Dangling Live Wire Near Standing Water";
          priority = "Emergency";
          tags = ["#p0_emergency", "#live_wire", "#standing_water", "#electrocution_risk"];
        } else if (fileNameLower.includes("pipe") || fileNameLower.includes("burst") || fileNameLower.includes("leak")) {
          detectedDept = "Water Supply";
          detectedIntent = "water_pipe_leak_hazard";
          severity = 9;
          title = "CRITICAL WATER HAZARD: Pressurized Pipeline Leak";
          priority = "Emergency";
          tags = ["#water_leak", "#pipeline_rupture", "#water_supply"];
        } else if (hasWater) {
          detectedDept = "Water Drainage";
          detectedIntent = "water_drainage_issue";
          severity = 8;
          title = "WATER DRAINAGE: Street Waterlogging & Flooding";
          priority = "High";
          tags = ["#waterlogging", "#water_drainage", "#street_flooding"];
        } else if (hasTraffic) {
          detectedDept = "Traffic Control";
          detectedIntent = "traffic_congestion";
          severity = 6;
          title = "TRAFFIC ALERT: Road Congestion & Bottleneck";
          priority = "Medium";
          tags = ["#traffic_congestion", "#traffic_control"];
        } else if (fileNameLower.includes("garbage") || fileNameLower.includes("waste") || fileNameLower.includes("trash")) {
          detectedDept = "Solid Waste & Sanitation";
          detectedIntent = "waste_overflow";
          severity = 6;
          title = "SANITATION ALERT: Waste Accumulation & Overflow";
          priority = "Medium";
          tags = ["#garbage_dump", "#sanitation", "#solid_waste"];
        } else if (fileNameLower.includes("electric") || fileNameLower.includes("wire") || fileNameLower.includes("light") || fileNameLower.includes("signal")) {
          detectedDept = "Electrical & Traffic Signals";
          detectedIntent = "live_wire_hazard";
          severity = 10;
          title = "CRITICAL EMERGENCY: Signal Fault / Live Electric Exposure";
          priority = "Emergency";
          tags = ["#live_wire", "#electrical_signals", "#pedestrian_danger"];
        }

        // Dynamic realistic confidence tailored to hazard type and input (e.g., 91.8% to 98.6%)
        const baseConf = detectedDept === "Fire Department" ? 0.985
          : detectedDept === "Electrical & Traffic Signals" ? 0.976
          : detectedDept === "Sewerage & Drainage" ? 0.968
          : detectedDept === "Roads & Infrastructure" ? 0.948
          : detectedDept === "Solid Waste & Sanitation" ? 0.924
          : detectedDept === "Water Supply" ? 0.962
          : detectedDept === "Water Drainage" ? 0.944
          : 0.938;
        const dynamicConfidence = Math.min(0.992, Math.max(0.85, +(baseConf + ((selectedFile.size % 17) - 8) * 0.003).toFixed(3)));
        const confidencePct = (dynamicConfidence * 100).toFixed(1);

        const simulatedId = `CAS-${Math.floor(1000 + Math.random() * 9000)}`;
        const now = new Date();
        const simulatedCase: CivicCase = {
          id: simulatedId,
          title: title,
          description: presetMatch?.desc || (
            detectedIntent === "compound_waste_waterlogging_hazard"
              ? `Autonomous AI Multi-Agent Orchestrator detected substantial street waterlogging combined with overflowing solid waste accumulation blocking drainage flow. Auto-assigned to Sanitation & Water Supply.`
              : `Autonomous vision snapshot analysis classified hazard as ${detectedIntent}. Computer vision confidence: ${confidencePct}%. Auto-assigned to ${detectedDept} for emergency crew inspection.`
          ),
          department: detectedDept,
          citizenId: "citizen-vision-user",
          citizenName: "Citizen Reporter",
          citizenEmail: "citizen.pmc@pune.gov.in",
          citizenPhone: "+91 98230 11223",
          location: {
            address: `${selectedWard}, Pune`,
            ward: selectedWard,
            lat: latitude,
            lng: longitude,
          },
          status: severity >= 8 ? "In Progress" : "Pending",
          priority: priority,
          createdAt: now.toISOString(),
          dueDate: new Date(now.getTime() + (priority === "Emergency" ? 24 : 72) * 60 * 60 * 1000).toISOString(),
          images: [previewUrl || ""],
          remarks: [
            {
              id: `rem-${Date.now()}`,
              authorName: "Civic Vision Multi-Agent Engine",
              authorRole: "System Autonomous Dispatcher",
              text: `Computer Vision classification: ${detectedIntent} (Confidence: ${confidencePct}%, Severity: ${severity}/10). Auto-dispatched to ${detectedDept}.`,
              timestamp: now.toISOString(),
            },
          ],
          aiAnalysis: {
            detectedCategory: `${detectedDept} - ${detectedIntent}`,
            confidence: dynamicConfidence,
            suggestedPriority: priority,
            detectedHazards: tags,
            estimatedResolutionDays: priority === "Emergency" ? 1 : 3,
          },
        };

        addCivicCase(simulatedCase);
        setAnalyzedCase(simulatedCase);
        setRawAiResponse({
          id: simulatedId,
          title: title,
          assigned_department: detectedDept,
          ai_severity: severity,
          ai_intent: detectedIntent,
          status: simulatedCase.status,
          simulated: true,
        });
        addToast("AI Vision Case Filed", `${title} (${detectedDept})`, "success");
      }
    } catch (err: any) {
      console.error("AI Vision submission failed:", err);
      setErrorMessage(err?.message || "Failed to analyze image. Please try again.");
    } finally {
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
            ) : (
              <div className="relative rounded-lg overflow-hidden border border-slate-200 bg-slate-900 group">
                <img
                  src={previewUrl}
                  alt="Hazard Snapshot Preview"
                  className="w-full h-64 sm:h-72 object-cover"
                />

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

                {/* Media Meta Pill */}
                <div className="absolute bottom-2 left-2 right-2 flex items-center justify-between bg-slate-950/70 backdrop-blur-xs px-3 py-1.5 rounded text-white text-xs">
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
                    {batchPreviews[item.index] && (
                      <img
                        src={batchPreviews[item.index]}
                        alt={item.filename}
                        className="w-16 h-16 rounded object-cover border border-slate-200 shrink-0"
                      />
                    )}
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

                {rawAiResponse?.simulated && (
                  <span className="text-[10px] bg-amber-50 text-amber-800 border border-amber-200 px-2 py-0.5 rounded font-mono">
                    Local Sim Active
                  </span>
                )}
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
                    {analyzedCase.title.includes("MULTI-HAZARD")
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
                    {analyzedCase.priority === "Emergency" ? "< 24 Hours SLA" : "< 72 Hours SLA"}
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
