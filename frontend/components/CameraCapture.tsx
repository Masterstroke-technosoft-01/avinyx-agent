"use client";

import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, Camera, Check, Loader2, RotateCcw, SwitchCamera, X } from "lucide-react";

type Props = {
  onCapture: (file: File) => void;
  className?: string;
  children?: React.ReactNode;
};

const photoName = () => `camera_${new Date().toISOString().replace(/[:.]/g, "-")}.jpg`;

const cameraError = (err: unknown) => {
  const name = err instanceof DOMException ? err.name : "";
  if (name === "NotAllowedError") return "Camera permission denied. Allow camera access in your browser and try again.";
  if (name === "NotFoundError") return "No camera was found on this device.";
  if (name === "NotReadableError") return "The camera is being used by another app. Close it and try again.";
  return "Could not open the camera. Please upload a photo instead.";
};

/** "Take photo" button: phones open their own camera app, computers get a live webcam window. */
export default function CameraCapture({ onCapture, className, children }: Props) {
  const [open, setOpen] = useState(false);
  const nativeInput = useRef<HTMLInputElement>(null);

  const handleClick = () => {
    // The phone camera app gives better photos and also works without HTTPS, which the live view needs
    if (window.matchMedia("(pointer: coarse)").matches) nativeInput.current?.click();
    else setOpen(true);
  };

  return (
    <>
      <button type="button" onClick={handleClick} className={className}>
        {children ?? (
          <>
            <Camera className="w-4 h-4" />
            <span>Take Photo</span>
          </>
        )}
      </button>
      <input
        ref={nativeInput}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          // Phones often call every photo "image.jpg"; a unique name keeps batch photos apart
          if (f) onCapture(new File([f], f.type === "image/jpeg" ? photoName() : f.name, { type: f.type }));
          e.target.value = "";
        }}
      />
      {open &&
        createPortal(
          <CameraDialog
            onClose={() => setOpen(false)}
            onCapture={(f) => {
              setOpen(false);
              onCapture(f);
            }}
          />,
          document.body
        )}
    </>
  );
}

function CameraDialog({ onClose, onCapture }: { onClose: () => void; onCapture: (file: File) => void }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [facing, setFacing] = useState<"environment" | "user">("environment");
  const [ready, setReady] = useState(false);
  const [canSwitch, setCanSwitch] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shot, setShot] = useState<{ file: File; url: string } | null>(null);

  // Camera runs only while this dialog is open
  useEffect(() => {
    let stream: MediaStream | null = null;
    let cancelled = false;
    const start = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("insecure");
      }
      const s = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      });
      if (cancelled) {
        s.getTracks().forEach((t) => t.stop());
        return;
      }
      stream = s;
      if (videoRef.current) videoRef.current.srcObject = s;
      const devices = await navigator.mediaDevices.enumerateDevices();
      if (!cancelled) setCanSwitch(devices.filter((d) => d.kind === "videoinput").length > 1);
    };
    start().catch((err) => {
      if (cancelled) return;
      setError(
        err instanceof Error && err.message === "insecure"
          ? "The browser only allows the camera on HTTPS or localhost. Please upload a photo instead."
          : cameraError(err)
      );
    });
    return () => {
      cancelled = true;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [facing]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  useEffect(() => {
    if (!shot) return;
    return () => URL.revokeObjectURL(shot.url);
  }, [shot]);

  const takePhoto = () => {
    const video = videoRef.current;
    if (!video?.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setError("Could not take the photo. Please try again.");
          return;
        }
        const file = new File([blob], photoName(), { type: "image/jpeg" });
        setShot({ file, url: URL.createObjectURL(file) });
      },
      "image/jpeg",
      0.92
    );
  };

  const secondary =
    "px-4 py-2 rounded-md border border-slate-300 text-slate-700 hover:bg-slate-50 text-xs font-semibold flex items-center gap-1.5";
  const primary =
    "px-4 py-2 rounded-md bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Take a photo"
      className="fixed inset-0 z-[10000] bg-slate-900/70 flex items-center justify-center p-4"
    >
      <div className="bg-white rounded-lg w-full max-w-2xl shadow-2xl overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Camera className="w-4 h-4 text-blue-600" />
            <span>Take a photo</span>
          </h3>
          <button type="button" onClick={onClose} aria-label="Close camera" className="text-slate-400 hover:text-slate-700 p-1">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="relative bg-slate-900 aspect-video flex items-center justify-center">
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            onLoadedData={() => setReady(true)}
            className={`w-full h-full object-contain ${shot || error ? "hidden" : ""}`}
          />
          {shot && !error && <img src={shot.url} alt="Captured photo" className="w-full h-full object-contain" />}
          {!ready && !error && <Loader2 className="absolute w-8 h-8 text-white animate-spin" />}
          {error && (
            <p role="alert" className="text-sm text-white px-6 text-center flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" />
              <span>{error}</span>
            </p>
          )}
        </div>

        <div className="px-4 py-3 flex items-center justify-center gap-3">
          {error ? (
            <button type="button" onClick={onClose} className={secondary}>
              Close
            </button>
          ) : shot ? (
            <>
              <button type="button" onClick={() => setShot(null)} className={secondary}>
                <RotateCcw className="w-4 h-4" />
                <span>Retake</span>
              </button>
              <button type="button" onClick={() => onCapture(shot.file)} className={primary}>
                <Check className="w-4 h-4" />
                <span>Use Photo</span>
              </button>
            </>
          ) : (
            <>
              {canSwitch && (
                <button
                  type="button"
                  onClick={() => {
                    setReady(false);
                    setFacing((f) => (f === "environment" ? "user" : "environment"));
                  }}
                  className={secondary}
                >
                  <SwitchCamera className="w-4 h-4" />
                  <span>Switch Camera</span>
                </button>
              )}
              <button type="button" onClick={takePhoto} disabled={!ready} className={primary}>
                <Camera className="w-4 h-4" />
                <span>Capture</span>
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
