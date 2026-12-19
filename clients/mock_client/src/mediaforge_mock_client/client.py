"""Minimal typed HTTP client for the MediaForge /api/v1 contract. Depends only on httpx."""

from __future__ import annotations

import time
import uuid
from typing import Any

import httpx

TERMINAL = {"SUCCEEDED", "FAILED", "CANCELED", "WAITING_BUDGET", "NEEDS_REVIEW"}


class ApiError(Exception):
    def __init__(self, status: int, problem: dict[str, Any]) -> None:
        super().__init__(f"{status} {problem.get('code')}: {problem.get('detail')}")
        self.status = status
        self.problem = problem


class MediaForgeClient:
    def __init__(self, base_url: str, token: str, timeout: float = 30.0) -> None:
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/api/v1", timeout=timeout, headers={"Authorization": f"Bearer {token}"}
        )

    def close(self) -> None:
        self._http.close()

    def _check(self, r: httpx.Response) -> Any:
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {"detail": r.text}
            raise ApiError(r.status_code, body)
        return r.json()

    def get(self, path: str, **params: Any) -> Any:
        return self._check(self._http.get(path, params={k: v for k, v in params.items() if v is not None}))

    def post(self, path: str, body: dict[str, Any], idempotency_key: str | None = None) -> Any:
        key = idempotency_key or uuid.uuid4().hex
        return self._check(self._http.post(path, json=body, headers={"Idempotency-Key": key}))

    # -- resources --------------------------------------------------------------------------------------

    def health(self) -> dict[str, Any]:
        return dict(self.get("/health"))

    def create_brand(self, **fields: Any) -> dict[str, Any]:
        return dict(self.post("/brands", fields))

    def add_destination(self, brand_id: str, platform: str, handle: str) -> dict[str, Any]:
        return dict(self.post(f"/brands/{brand_id}/destination-accounts", {"platform": platform, "handle": handle}))

    def create_topic(self, brand_id: str, title: str, **fields: Any) -> dict[str, Any]:
        return dict(self.post(f"/brands/{brand_id}/topics", {"title": title, **fields}))

    def topics(self, brand_id: str) -> list[dict[str, Any]]:
        return list(self.get(f"/brands/{brand_id}/topics")["items"])

    def set_budget(self, period: str, amount_minor: int, currency: str = "INR") -> dict[str, Any]:
        return dict(
            self.post(
                "/budgets",
                {"scope_type": "global", "period": period, "cap": {"amount_minor": amount_minor, "currency": currency}},
            )
        )

    def start_angle_job(self, brand_id: str, count: int) -> dict[str, Any]:
        return dict(self.post(f"/brands/{brand_id}/angle-jobs", {"count": count}))

    def wait_for_job(self, job_id: str, timeout_s: float = 60.0, poll_s: float = 0.5) -> dict[str, Any]:
        """Polling, as mobile clients will (never hold a connection open for long-running work)."""
        deadline = time.monotonic() + timeout_s
        while True:
            job = dict(self.get(f"/jobs/{job_id}"))
            if job["status"] in TERMINAL:
                return job
            if time.monotonic() > deadline:
                raise TimeoutError(f"job {job_id} still {job['status']}")
            time.sleep(poll_s)

    def usage(self, period: str) -> dict[str, Any]:
        return dict(self.get("/usage", period=period))
