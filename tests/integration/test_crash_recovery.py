"""Acceptance criterion 1.7: a worker killed mid-step resumes without duplicating a completed paid step."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import func, select

from mediaforge.catalog.service import create_brand
from mediaforge.discovery.models import Topic
from mediaforge.finance import service as fin
from mediaforge.finance.models import CostEvent
from mediaforge.jobs.models import Job, JobStep
from mediaforge.jobs.runner import enqueue
from mediaforge.media.adapters.llm import charged_keys
from mediaforge.platform.clock import budget_period, utcnow
from mediaforge.platform.money import Money

pytestmark = pytest.mark.slow


def _env(settings, **extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEDIAFORGE_")}
    env.update(
        {
            "MEDIAFORGE_DATA_DIR": str(settings.data_dir),
            "MEDIAFORGE_MOCK_LEDGER_PATH": str(settings.mock_ledger_path),
            "MEDIAFORGE_WORKER_LEASE_S": "1.0",
            "MEDIAFORGE_WORKER_POLL_INTERVAL_S": "0.05",
            "MEDIAFORGE_RETRY_BASE_S": "0.01",
        }
    )
    if settings.database_url:
        env["MEDIAFORGE_DATABASE_URL"] = settings.database_url
    env.update(extra)
    return env


def _start_worker(settings, **extra: str) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [sys.executable, "-m", "mediaforge.cli", "worker"],
        env=_env(settings, **extra),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def _setup(db, owner_id: str, count: int = 4) -> tuple[str, str]:
    with db.session() as s:
        b = create_brand(s, owner_id, name="B", niche="engineering", audience="all", languages=["en"])
        fin.set_budget(s, owner_id, "global", None, budget_period(utcnow(), "Asia/Kolkata"), Money.of(5000, "INR"))
        j = enqueue(
            s,
            owner_id,
            "propose_angles",
            {"brand_id": b.id, "count": count},
            actor="test",
            subject_id=b.id,
            simulated=True,
        )
        return b.id, j.id


def _wait(db, job_id: str, statuses: tuple[str, ...], timeout: float = 30) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with db.session() as s:
            st = s.get(Job, job_id).status
        if st in statuses:
            return st
        time.sleep(0.1)
    raise AssertionError(f"job {job_id} stuck in {st}")


def _assert_exactly_once(db, settings: object, job_id: str, brand_id: str, count: int) -> None:
    keys = charged_keys(Path(settings.mock_ledger_path))  # type: ignore[attr-defined]
    assert keys.count(f"mf-{job_id}:generate") == 1, keys
    with db.session() as s:
        assert (
            s.scalar(select(func.count()).select_from(CostEvent).where(CostEvent.group_key == f"{job_id}:generate"))
            == 1
        )
        assert s.scalar(select(func.count()).select_from(Topic).where(Topic.brand_id == brand_id)) == count


def test_crash_after_paid_call_before_checkpoint(db, owner, settings):
    brand_id, job_id = _setup(db, owner.owner_id)
    p = _start_worker(settings, MEDIAFORGE_FAULT_INJECTION="crash_after_submit:propose_angles.generate")
    assert p.wait(30) == 137  # hard exit right after the provider charged us
    with db.session() as s:
        step = s.scalar(select(JobStep).where(JobStep.job_id == job_id, JobStep.order == 0))
        assert step.status == "running"
        assert step.checkpoint["phase"] == "submitting"
    assert len(charged_keys(settings.mock_ledger_path)) == 1

    p2 = _start_worker(settings)
    try:
        assert _wait(db, job_id, ("SUCCEEDED", "FAILED", "NEEDS_REVIEW")) == "SUCCEEDED"
    finally:
        p2.send_signal(signal.SIGTERM)
        p2.wait(10)
    _assert_exactly_once(db, settings, job_id, brand_id, 4)


def test_sigkill_during_slow_provider_call(db, owner, settings):
    brand_id, job_id = _setup(db, owner.owner_id, count=3)
    p = _start_worker(settings, MEDIAFORGE_MOCK_LLM_DELAY_S="2.0")
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        with db.session() as s:
            step = s.scalar(select(JobStep).where(JobStep.job_id == job_id, JobStep.order == 0))
            if step.checkpoint.get("phase") == "submitting":
                break
        time.sleep(0.05)
    p.send_signal(signal.SIGKILL)
    p.wait(10)
    p2 = _start_worker(settings)
    try:
        assert _wait(db, job_id, ("SUCCEEDED", "FAILED", "NEEDS_REVIEW")) == "SUCCEEDED"
    finally:
        p2.send_signal(signal.SIGTERM)
        p2.wait(10)
    _assert_exactly_once(db, settings, job_id, brand_id, 3)
    with db.session() as s:
        step = s.scalar(select(JobStep).where(JobStep.job_id == job_id, JobStep.order == 0))
        assert step.attempts == 2  # reclaimed after lease expiry
