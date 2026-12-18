import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.rate_limit import SlidingWindowLimiter, client_key


def test_per_device_limit_and_message():
    lim = SlidingWindowLimiter("complaints", per_client=3, total=100, window_s=600)
    for _ in range(3):
        lim.check("a")
    with pytest.raises(HTTPException) as e:
        lim.check("a")
    assert e.value.status_code == 429
    assert "this device" in e.value.detail and "10 minutes" in e.value.detail
    assert int(e.value.headers["Retry-After"]) > 590
    lim.check("b")  # another device is not affected


def test_total_limit_across_devices():
    lim = SlidingWindowLimiter("complaints", per_client=10, total=4, window_s=600)
    for k in "abcd":
        lim.check(k)
    with pytest.raises(HTTPException) as e:
        lim.check("e")
    assert "everyone" in e.value.detail


def test_window_expires(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: now[0])
    lim = SlidingWindowLimiter("complaints", per_client=1, total=10, window_s=60)
    lim.check("a")
    with pytest.raises(HTTPException) as e:
        lim.check("a")
    assert "1 minute " in e.value.detail
    now[0] += 61
    lim.check("a")


def _app(lim):
    app = FastAPI()

    @app.post("/x")
    def x(request: rate_limit.Request):
        lim.check(client_key(request))
        return {"key": client_key(request)}

    return app


def test_client_key_trusts_header_only_from_this_machine():
    lim = SlidingWindowLimiter("t", per_client=100, total=100, window_s=60)
    local = TestClient(_app(lim), client=("127.0.0.1", 5000))
    assert local.post("/x", headers={"x-civic-client-ip": "203.0.113.7"}).json()["key"] == "203.0.113.7"
    assert local.post("/x").json()["key"] == "127.0.0.1"
    remote = TestClient(_app(lim), client=("198.51.100.2", 5000))
    assert remote.post("/x", headers={"x-civic-client-ip": "203.0.113.7"}).json()["key"] == "198.51.100.2"


def test_case_routes_have_the_limits():
    from app.api.v1.cases import router
    deps = {
        r.path: [d.dependency for d in r.dependencies]
        for r in router.routes
        if "POST" in getattr(r, "methods", set())
    }
    for path in ("", "/", "/media-only"):
        assert rate_limit.limit_case_filing in deps[path], (path, sorted(deps))
    assert rate_limit.limit_batch_scan in deps["/analyze-batch"]
