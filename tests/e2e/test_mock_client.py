"""Acceptance criterion 1.10: an independent client (HTTP only) completes a scenario against real
api + worker processes."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from mediaforge.identity.service import create_owner, issue_token
from mediaforge.models import open_database

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.slow


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_independent_client_end_to_end(tmp_path):
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEDIAFORGE_")}
    env |= {
        "MEDIAFORGE_DATA_DIR": str(tmp_path),
        "MEDIAFORGE_PORT": str(port),
        "MEDIAFORGE_WORKER_POLL_INTERVAL_S": "0.1",
    }
    subprocess.run([sys.executable, "-m", "mediaforge.cli", "migrate"], env=env, check=True, capture_output=True)
    db = open_database(f"sqlite:///{(tmp_path / 'mediaforge.db').resolve()}")
    with db.session() as s:
        token = issue_token(s, create_owner(s, "e2e").id)
    db.dispose()

    api = subprocess.Popen(
        [sys.executable, "-m", "mediaforge.cli", "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    worker = subprocess.Popen(
        [sys.executable, "-m", "mediaforge.cli", "worker"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                if httpx.get(base + "/api/v1/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        client_env = {k: v for k, v in os.environ.items() if not k.startswith("MEDIAFORGE_")}
        client_env["PYTHONPATH"] = str(ROOT / "clients" / "mock_client" / "src")
        out = subprocess.run(
            [sys.executable, "-m", "mediaforge_mock_client", "--base-url", base, "--token", token],
            env=client_env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert out.returncode == 0, out.stdout + out.stderr
        result = json.loads(out.stdout)
        assert result["mode"] == "mock"
        assert result["job_status"] == "SUCCEEDED"
        assert result["job_stages"] == ["done", "done"]
        assert result["backlog_size"] >= 3
        assert result["spend_minor"] == result["simulated_spend_minor"] > 0  # all spend is simulated
    finally:
        for p in (api, worker):
            p.send_signal(signal.SIGTERM)
            p.wait(10)
