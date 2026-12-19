"""Fold the implemented Increment 1 operations into the product API contract.

docs/api/openapi.yaml is the contract for the whole product. Operations of later increments stay
as drafted and are marked ``x-increment``. Operations that exist in code are copied from the
OpenAPI document that FastAPI generates, so the two cannot drift: tests/contract/test_contract_sync.py
fails when they differ. Run this only when a contract change has been agreed:

    uv run python scripts/sync_contract.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mediaforge.api.app import create_app  # noqa: E402

DOC = ROOT / "docs/api/openapi.yaml"
IMPLEMENTED = ROOT / "docs/api/openapi-v1-implemented.json"
PREFIX = "/api/v1"
METHODS = {"get", "post", "put", "patch", "delete"}


def implemented_spec() -> dict[str, Any]:
    return create_app().openapi()


def strip_prefix(path: str) -> str:
    return path.removeprefix(PREFIX) or "/"


def to_template(path: str) -> str:
    """'/brands/{brandId}/x' and '/brands/{brand_id}/x' compare equal."""
    import re

    return re.sub(r"\{[^}]+\}", "{}", path)


def sync() -> None:
    doc = yaml.safe_load(DOC.read_text(encoding="utf-8"))
    impl = implemented_spec()
    IMPLEMENTED.write_text(json.dumps(impl, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    impl_paths = {strip_prefix(p): item for p, item in impl["paths"].items()}
    impl_templates = {to_template(p) for p in impl_paths}
    new_paths: dict[str, Any] = {}
    # Keep the drafted order: implemented paths first, then later increments.
    for path, item in impl_paths.items():
        new_paths[path] = item
    for path, item in doc["paths"].items():
        if to_template(path) in impl_templates:
            merged = new_paths[next(p for p in impl_paths if to_template(p) == to_template(path))]
            for method, op in item.items():
                if method in METHODS and method not in merged:
                    op.setdefault("x-increment", "2+")
                    merged[method] = op
                elif method == "parameters" and not all(m in merged for m in item if m in METHODS):
                    merged.setdefault("parameters", item["parameters"])
            continue
        for method, op in item.items():
            if method in METHODS:
                op.setdefault("x-increment", "2+")
        new_paths[path] = item
    doc["paths"] = new_paths

    schemas = doc["components"]["schemas"]
    schemas.update(impl["components"]["schemas"])
    # Drop drafted schemas that nothing references any more (replaced by implemented ones).
    while True:
        text = json.dumps(doc)
        unused = [n for n in schemas if f'"#/components/schemas/{n}"' not in text]
        if not unused:
            break
        for n in unused:
            del schemas[n]
    doc["components"]["securitySchemes"]["ownerToken"] = impl["components"]["securitySchemes"]["ownerToken"]
    doc["info"]["version"] = "1.0.0-draft.2"
    doc["info"]["description"] = doc["info"]["description"].replace(
        "Draft contract for Increment 0 review (19 Dec 2026). Not implemented yet.",
        "Product contract. Operations without `x-increment` are implemented (Increment 1) and are copied\n"
        "from the code-generated document docs/api/openapi-v1-implemented.json; a test keeps them equal.\n"
        "Operations marked `x-increment: 2+` are drafts for later increments and may still change.",
    )
    DOC.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")
    print(f"synced {len(impl_paths)} implemented paths into {DOC.relative_to(ROOT)}")


if __name__ == "__main__":
    sync()
