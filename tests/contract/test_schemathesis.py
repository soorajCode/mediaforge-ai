"""Acceptance criterion 1.9: property-based fuzzing of every operation finds no 5xx and every response
conforms to the published OpenAPI schema."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
import schemathesis
from hypothesis import HealthCheck, settings
from schemathesis.specs.openapi.checks import (
    missing_required_header,
    negative_data_rejection,
    positive_data_acceptance,
)

from mediaforge.api.app import create_app
from mediaforge.catalog.service import create_brand, load_capability_profiles
from mediaforge.identity.service import create_owner, issue_token
from mediaforge.jobs.services import build_services
from mediaforge.models import open_database
from mediaforge.platform.config import Settings

COUNTER = {"requests": 0}
_tmp = Path(tempfile.mkdtemp(prefix="mf-fuzz-"))
_settings = Settings(data_dir=_tmp, mock_ledger_path=_tmp / "ledger.jsonl")
_db = open_database(_settings.resolved_database_url)
_db.create_all()
with _db.session() as s:
    load_capability_profiles(s)
    _owner = create_owner(s, "fuzz")
    TOKEN = issue_token(s, _owner.id)
    create_brand(s, _owner.id, name="Fuzz brand", niche="n", audience="a", languages=["en"])
APP = create_app(_settings, _db, build_services(_settings))

schema = schemathesis.openapi.from_asgi("/api/v1/openapi.json", APP)


@pytest.mark.slow
@schema.parametrize()
@settings(max_examples=45, deadline=None, suppress_health_check=list(HealthCheck))
def test_api_conforms_to_schema(case: schemathesis.Case) -> None:
    COUNTER["requests"] += 1
    # Excluded checks and why:
    # - positive_data_acceptance: schema-valid requests for random IDs are correctly rejected with 404/409.
    # - negative_data_rejection / missing_required_header: the harness re-adds the Authorization header the
    #   fuzzer removed, and unknown query parameters are deliberately ignored (tolerant reader).
    # Authentication itself is covered by tests/contract/test_authz.py.
    case.call_and_validate(
        headers={"Authorization": f"Bearer {TOKEN}"},
        excluded_checks=[positive_data_acceptance, negative_data_rejection, missing_required_header],
    )


@pytest.mark.slow
def test_enough_requests_were_generated() -> None:
    # runs after the parametrized test in file order
    assert COUNTER["requests"] >= 1000, COUNTER
