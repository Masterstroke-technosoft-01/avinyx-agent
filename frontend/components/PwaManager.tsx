"use client";

import { useCallback, useEffect } from "react";
import { syncQueuedComplaints } from "../lib/offlineQueue";
import { useApp } from "../context/AppContext";

export default function PwaManager() {
  const { addBackendCase } = useApp();

  const runSync = useCallback(async () => {
    if (typeof navigator !== "undefined" && !navigator.onLine) return;
    const result = await syncQueuedComplaints();
    for (const created of result.syncedCases) {
      addBackendCase(created);
    }
  }, [addBackendCase]);

  useEffect(() => {
    if (typeof window !== "undefined" && "serviceWorker" in navigator) {
      // Dev chunk URLs are not content-hashed, so the SW cache would serve stale JS
      // after every edit (hydration mismatch). Only run it in production; clear it in dev.
      if (process.env.NODE_ENV !== "production") {
        navigator.serviceWorker.getRegistrations().then((regs) => regs.forEach((r) => r.unregister()));
        if ("caches" in window) {
          caches.keys().then((keys) => keys.filter((k) => k.startsWith("civiccare-pwa")).forEach((k) => caches.delete(k)));
        }
        return;
      }

      navigator.serviceWorker
        .register("/sw.js", { scope: "/" })
        .catch((err) => console.warn("Service worker registration failed:", err));

      const onSwMessage = (event: MessageEvent) => {
        if (event.data?.type === "SYNC_COMPLAINTS") {
          void runSync();
        }
      };
      navigator.serviceWorker.addEventListener("message", onSwMessage);

      return () => {
        navigator.serviceWorker.removeEventListener("message", onSwMessage);
      };
    }
  }, [runSync]);

  useEffect(() => {
    const handleOnline = () => {
      void runSync();
    };

    window.addEventListener("online", handleOnline);
    if (navigator.onLine) {
      void Promise.resolve().then(() => runSync());
    }

    return () => {
      window.removeEventListener("online", handleOnline);
    };
  }, [runSync]);

  return null;
}
