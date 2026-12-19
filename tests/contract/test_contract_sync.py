"""Acceptance 1.9: the implementation matches the agreed contract.

The product contract (docs/api/openapi.yaml) must contain every implemented operation exactly as
FastAPI generates it, and every schema those operations reference. The committed export
(docs/api/openapi-v1-implemented.json) must be current. Regenerate both, after an agreed change,
with ``uv run python scripts/sync_contract.py``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from mediaforge.api.app import create_app

ROOT = Path(__file__).resolve().parents[2]
METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def implemented() -> dict[str, Any]:
    return create_app().openapi()


@pytest.fixture(scope="module")
def contract() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "docs/api/openapi.yaml").read_text(encoding="utf-8"))


def _refs(node: Any) -> set[str]:
    return set(re.findall(r'"#/components/schemas/([^"]+)"', json.dumps(node)))


def _closure(names: set[str], schemas: dict[str, Any]) -> set[str]:
    seen: set[str] = set()
    todo = list(names)
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        todo.extend(_refs(schemas[n]) - seen)
    return seen


def test_committed_export_is_current(implemented):
    committed = json.loads((ROOT / "docs/api/openapi-v1-implemented.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(implemented)), "run: uv run python scripts/sync_contract.py"


def test_every_implemented_operation_is_in_the_contract_unchanged(implemented, contract):
    mismatched = []
    for path, item in implemented["paths"].items():
        doc_item = contract["paths"].get(path.removeprefix("/api/v1"), {})
        for method, op in item.items():
            if method not in METHODS:
                continue
            doc_op = doc_item.get(method)
            if doc_op is None or "x-increment" in doc_op or doc_op != json.loads(json.dumps(op)):
                mismatched.append(f"{method.upper()} {path}")
    assert mismatched == []


def test_referenced_schemas_and_security_match(implemented, contract):
    impl_schemas = implemented["components"]["schemas"]
    used = _closure(_refs(implemented["paths"]), impl_schemas)
    differing = [n for n in sorted(used) if contract["components"]["schemas"].get(n) != impl_schemas[n]]
    assert differing == []
    assert (
        contract["components"]["securitySchemes"]["ownerToken"]
        == implemented["components"]["securitySchemes"]["ownerToken"]
    )


def test_contract_operations_not_implemented_are_marked_for_later_increments(implemented, contract):
    impl_ops = {
        (m, p.removeprefix("/api/v1")) for p, item in implemented["paths"].items() for m in item if m in METHODS
    }
    unmarked = [
        f"{m.upper()} {p}"
        for p, item in contract["paths"].items()
        for m, op in item.items()
        if m in METHODS and (m, p) not in impl_ops and "x-increment" not in op
    ]
    assert unmarked == []


def test_every_operation_requires_the_owner_token_except_health(implemented):
    open_ops = [
        f"{m.upper()} {p}"
        for p, item in implemented["paths"].items()
        for m, op in item.items()
        if m in METHODS and not op.get("security")
    ]
    assert open_ops == ["GET /api/v1/health"]
