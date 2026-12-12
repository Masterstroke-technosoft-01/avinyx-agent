export type QueuedComplaintKind = "complaint" | "media-only";

export interface QueuedComplaint {
  id: string;
  kind: QueuedComplaintKind;
  createdAt: string;
  title?: string;
  description?: string;
  ward?: string;
  latitude?: string;
  longitude?: string;
  notify_me_via?: string;
  file?: Blob;
  fileName?: string;
  fileType?: string;
  status: "pending" | "syncing" | "failed";
  attempts: number;
  lastError?: string;
}

export interface SyncSummary {
  synced: number;
  failed: number;
  remaining: number;
  syncedCases: Record<string, unknown>[];
}

export class BackendOfflineError extends Error {
  constructor(message = "Offline or backend unreachable") {
    super(message);
    this.name = "BackendOfflineError";
  }
}

const DB_NAME = "civiccare-offline-db";
const DB_VERSION = 1;
const STORE_NAME = "pending-complaints";
const FEED_CACHE_KEY = "civiccare-public-feed-cache-v1";
const QUEUE_EVENT = "civiccare:offline-queue-updated";
export const CASE_SYNCED_EVENT = "civiccare:case-synced";

let activeSyncPromise: Promise<SyncSummary> | null = null;

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof window === "undefined" || !("indexedDB" in window)) {
      reject(new Error("IndexedDB is not supported in this browser."));
      return;
    }
    const req = window.indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error("Failed to open IndexedDB."));
  });
}

function notifyQueueChange() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(QUEUE_EVENT));
  }
}

export function subscribeQueueChanges(cb: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  window.addEventListener(QUEUE_EVENT, cb);
  return () => window.removeEventListener(QUEUE_EVENT, cb);
}

export async function getQueuedComplaints(): Promise<QueuedComplaint[]> {
  try {
    const db = await openDb();
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readonly");
      const store = tx.objectStore(STORE_NAME);
      const req = store.getAll();
      req.onsuccess = () => {
        const items = (req.result as QueuedComplaint[]) || [];
        items.sort((a, b) => a.createdAt.localeCompare(b.createdAt));
        resolve(items);
      };
      req.onerror = () => reject(req.error);
    });
  } catch {
    return [];
  }
}

async function putQueuedComplaint(item: QueuedComplaint): Promise<void> {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put(item);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  notifyQueueChange();
}

export async function removeQueuedComplaint(id: string): Promise<void> {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).delete(id);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  notifyQueueChange();
}

export async function enqueueOfflineComplaint(
  input: Omit<QueuedComplaint, "id" | "createdAt" | "status" | "attempts">
): Promise<QueuedComplaint> {
  const id = `OFFLINE-${Date.now().toString(36).toUpperCase()}-${Math.random()
    .toString(36)
    .slice(2, 6)
    .toUpperCase()}`;

  const item: QueuedComplaint = {
    ...input,
    id,
    createdAt: new Date().toISOString(),
    status: "pending",
    attempts: 0,
  };

  await putQueuedComplaint(item);

  // Ask Service Worker for Background Sync if supported
  if (typeof navigator !== "undefined" && "serviceWorker" in navigator) {
    try {
      const reg = await navigator.serviceWorker.ready;
      const syncReg = reg as ServiceWorkerRegistration & {
        sync?: { register: (tag: string) => Promise<void> };
      };
      if (syncReg.sync) {
        await syncReg.sync.register("sync-complaints");
      }
    } catch {
      // Background Sync is optional; online listener handles retry everywhere
    }
  }

  return item;
}

export function canUseLocalhostFallback(): boolean {
  if (typeof window === "undefined") return false;
  return window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
}

function buildFormDataFromItem(item: QueuedComplaint): FormData {
  const fd = new FormData();
  if (item.kind === "complaint") {
    if (item.title) fd.append("title", item.title);
    if (item.description) fd.append("description", item.description);
  }
  if (item.ward) fd.append("ward", item.ward);
  if (item.latitude) fd.append("latitude", item.latitude);
  if (item.longitude) fd.append("longitude", item.longitude);
  if (item.notify_me_via) fd.append("notify_me_via", item.notify_me_via);
  if (item.file) {
    const fileObj =
      item.file instanceof File
        ? item.file
        : new File([item.file], item.fileName || "offline-evidence.jpg", {
            type: item.fileType || item.file.type || "image/jpeg",
          });
    fd.append("file", fileObj);
  }
  return fd;
}

async function parseErrorDetail(res: Response): Promise<string | null> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return String(data.detail[0].msg);
  } catch {
    // Not JSON (e.g. Next.js proxy 500 HTML when FastAPI is down)
  }
  return null;
}

/**
 * Posts a FormData payload to FastAPI via the Next.js `/api/backend` proxy,
 * falling back to direct `localhost:8001` only when running locally.
 * Throws `BackendOfflineError` if offline or backend is unreachable.
 */
export async function submitCaseFormData<T = Record<string, unknown>>(
  endpoint: "/cases" | "/cases/media-only",
  formData: FormData
): Promise<T> {
  if (typeof navigator !== "undefined" && !navigator.onLine) {
    throw new BackendOfflineError("Device is offline.");
  }

  const urls = [`/api/backend${endpoint}`];
  if (canUseLocalhostFallback()) {
    urls.push(`http://localhost:8001/api/v1${endpoint}`);
  }

  let sawNetworkOrGatewayFailure = false;

  for (const url of urls) {
    try {
      const res = await fetch(url, { method: "POST", body: formData });
      if (res.ok) {
        return await res.json();
      }
      const detail = await parseErrorDetail(res);
      // 4xx validation / auth errors or 500 with structured JSON error from FastAPI
      if (res.status < 500 || (res.status === 500 && detail)) {
        throw new Error(detail || `Server error (${res.status})`);
      }
      // Proxy returned 500 HTML / 502 / 503 / 504 because FastAPI is offline
      sawNetworkOrGatewayFailure = true;
    } catch (err) {
      if (err instanceof BackendOfflineError) throw err;
      // If it was an explicit HTTP 4xx/JSON error thrown above, rethrow immediately
      if (err instanceof Error && !/Failed to fetch|NetworkError|Load failed|fetch/i.test(err.message)) {
        throw err;
      }
      sawNetworkOrGatewayFailure = true;
    }
  }

  if (sawNetworkOrGatewayFailure) {
    throw new BackendOfflineError("Backend server is currently unreachable.");
  }
  throw new BackendOfflineError();
}

export async function syncQueuedComplaints(): Promise<SyncSummary> {
  if (activeSyncPromise) return activeSyncPromise;

  activeSyncPromise = (async () => {
    const items = await getQueuedComplaints();
    if (items.length === 0) {
      return { synced: 0, failed: 0, remaining: 0, syncedCases: [] };
    }
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      return { synced: 0, failed: 0, remaining: items.length, syncedCases: [] };
    }

    let synced = 0;
    let failed = 0;
    const syncedCases: Record<string, unknown>[] = [];

    for (const item of items) {
      if (item.status === "failed" && item.attempts >= 3) {
        failed++;
        continue;
      }

      await putQueuedComplaint({ ...item, status: "syncing" });

      try {
        const endpoint = item.kind === "media-only" ? "/cases/media-only" : "/cases";
        const fd = buildFormDataFromItem(item);
        const created = await submitCaseFormData(endpoint, fd);
        await removeQueuedComplaint(item.id);
        synced++;
        syncedCases.push(created);

        if (typeof window !== "undefined") {
          window.dispatchEvent(new CustomEvent(CASE_SYNCED_EVENT, { detail: created }));
        }
      } catch (err) {
        if (err instanceof BackendOfflineError) {
          await putQueuedComplaint({
            ...item,
            status: "pending",
            attempts: item.attempts + 1,
            lastError: err.message,
          });
          break; // Stop trying remaining items until network/backend is reachable
        } else {
          failed++;
          await putQueuedComplaint({
            ...item,
            status: "failed",
            attempts: item.attempts + 1,
            lastError: err instanceof Error ? err.message : "Sync failed",
          });
        }
      }
    }

    const remainingItems = await getQueuedComplaints();
    return { synced, failed, remaining: remainingItems.length, syncedCases };
  })().finally(() => {
    activeSyncPromise = null;
  });

  return activeSyncPromise;
}

export function saveCachedPublicFeed(rows: unknown[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(
      FEED_CACHE_KEY,
      JSON.stringify({ updatedAt: new Date().toISOString(), rows })
    );
  } catch {
    // Ignore storage quota errors
  }
}

export function loadCachedPublicFeed<T = unknown>(): { updatedAt: string; rows: T[] } | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(FEED_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed?.rows)) return parsed;
    return null;
  } catch {
    return null;
  }
}
