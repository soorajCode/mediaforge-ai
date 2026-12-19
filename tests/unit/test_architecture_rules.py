"""Static rules from the architecture (ADR-0001/0006, BR §8)."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "mediaforge"
STATUS_WRITERS = {"workflow/service.py"}
# Ledger rows and idempotency records have their own lifecycle, not workflow-machine state.
STATUS_EXEMPT = {"finance/service.py"}


def _py_files():
    return [p for p in SRC.rglob("*.py") if "__pycache__" not in p.parts]


def test_status_is_only_assigned_by_the_workflow_service():
    offenders = []
    for p in _py_files():
        rel = str(p.relative_to(SRC))
        if rel in STATUS_WRITERS | STATUS_EXEMPT:
            continue
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Attribute) and tgt.attr == "status":
                        offenders.append(f"{rel}:{node.lineno}")
    assert offenders == [], f"direct status mutation outside workflow service: {offenders}"


def test_adapters_only_imported_by_registry():
    offenders = []
    for p in _py_files():
        rel = str(p.relative_to(SRC))
        if rel.startswith("media/adapters/") or rel == "media/registry.py":
            continue
        for node in ast.walk(ast.parse(p.read_text())):
            mod = node.module if isinstance(node, ast.ImportFrom) else None
            if mod and mod.startswith("mediaforge.media.adapters"):
                offenders.append(rel)
    # jobs.services builds the container via the registry; tests may import adapters directly
    assert offenders == [], offenders


def test_no_shell_true_anywhere():
    for p in _py_files():
        assert "shell=True" not in p.read_text(), p


def test_mock_client_does_not_import_server_code():
    client = Path(__file__).resolve().parents[2] / "clients" / "mock_client" / "src"
    for p in client.rglob("*.py"):
        tree = ast.parse(p.read_text())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            assert not any(n == "mediaforge" or n.startswith("mediaforge.") for n in names), p
