"""Simple in-memory limits for the complaint endpoints, which anyone can call without signing in.

Each device may file a set number of cases in a time window, and all devices together have a larger cap,
so a script that fakes many addresses still cannot flood the system.
Counts live in this process only: they reset when the backend restarts and are not shared between workers.
"""
import ipaddress
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import settings

# Set by the frontend's proxy.ts. Trusted only when the request comes from this machine (the Next.js server).
CLIENT_IP_HEADER = "x-civic-client-ip"


class SlidingWindowLimiter:
    def __init__(self, name: str, per_client: int, total: int, window_s: int):
        self.name = name
        self.per_client = per_client
        self.total = total
        self.window_s = window_s
        self._hits: dict[str, deque] = defaultdict(deque)
        self._all: deque = deque()
        self._lock = threading.Lock()

    def _trim(self, q: deque, now: float) -> None:
        while q and q[0] <= now - self.window_s:
            q.popleft()

    def check(self, key: str) -> None:
        """Count one request for `key`, or raise 429 if it is over a limit (a refused request is not counted)."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            self._trim(q, now)
            self._trim(self._all, now)
            if len(q) >= self.per_client:
                wait = q[0] + self.window_s - now
                who = "this device"
            elif len(self._all) >= self.total:
                wait = self._all[0] + self.window_s - now
                who = "everyone right now"
            else:
                q.append(now)
                self._all.append(now)
                if len(self._hits) > 10_000:  # drop devices with no recent requests
                    for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.window_s]:
                        del self._hits[k]
                return
        minutes = max(1, math.ceil(wait / 60))
        raise HTTPException(
            status_code=429,
            detail=(
                f"Too many {self.name} from {who}. "
                f"Please wait {minutes} minute{'s' if minutes != 1 else ''} and try again."
            ),
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._all.clear()


def _is_local(host: str | None) -> bool:
    if not host:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host == "localhost"
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback


def client_key(request: Request) -> str:
    peer = request.client.host if request.client else None
    if _is_local(peer):
        forwarded = (request.headers.get(CLIENT_IP_HEADER) or "").strip()
        if forwarded:
            return forwarded
    return peer or "unknown"


case_filing_limiter = SlidingWindowLimiter(
    "complaints",
    per_client=settings.CASE_FILING_LIMIT_PER_DEVICE,
    total=settings.CASE_FILING_LIMIT_TOTAL,
    window_s=settings.RATE_LIMIT_WINDOW_SECONDS,
)
batch_scan_limiter = SlidingWindowLimiter(
    "multi-image scans",
    per_client=settings.BATCH_SCAN_LIMIT_PER_DEVICE,
    total=settings.BATCH_SCAN_LIMIT_TOTAL,
    window_s=settings.RATE_LIMIT_WINDOW_SECONDS,
)


def limit_case_filing(request: Request) -> None:
    case_filing_limiter.check(client_key(request))


def limit_batch_scan(request: Request) -> None:
    batch_scan_limiter.check(client_key(request))
