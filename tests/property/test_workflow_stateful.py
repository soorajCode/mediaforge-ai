"""Acceptance criterion 1.5: invalid transitions are rejected and every valid one writes exactly one audit
event. Hypothesis drives >= 500 random transition sequences through the real service and database."""

from __future__ import annotations

import tempfile
from pathlib import Path

from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule
from sqlalchemy import func, select

from mediaforge.catalog.service import create_brand
from mediaforge.discovery.models import Topic
from mediaforge.identity.service import create_owner
from mediaforge.models import open_database
from mediaforge.platform.errors import InvalidTransition, VersionConflict
from mediaforge.workflow.machines import JOB, TOPIC
from mediaforge.workflow.models import AuditEvent
from mediaforge.workflow.service import record_creation, transition

_DB = open_database(f"sqlite:///{Path(tempfile.mkdtemp()) / 'prop.db'}")
_DB.create_all()
with _DB.session() as _s:
    OWNER = create_owner(_s, "prop").id
    BRAND = create_brand(_s, OWNER, name="P", niche="n", audience="a", languages=["en"]).id

ALL_TOPIC_STATES = sorted(TOPIC.states)
RUNS = {"n": 0}


class TopicWorkflow(RuleBasedStateMachine):
    @initialize()
    def create(self) -> None:
        RUNS["n"] += 1
        with _DB.session() as s:
            t = Topic(owner_id=OWNER, brand_id=BRAND, title="t", normalized_title="t")
            s.add(t)
            s.flush()
            record_creation(s, t, TOPIC, actor="prop")
            self.topic_id = t.id
        self.model_state = "candidate"
        self.model_version = 0
        self.valid = 0

    @rule(target_state=st.sampled_from(ALL_TOPIC_STATES), stale=st.booleans())
    def attempt(self, target_state: str, stale: bool) -> None:
        expected = self.model_version - 1 if stale and self.model_version > 0 else self.model_version
        should_succeed = TOPIC.can(self.model_state, target_state) and expected == self.model_version
        try:
            with _DB.session() as s:
                t = s.get(Topic, self.topic_id)
                transition(s, t, TOPIC, target_state, actor="prop", expected_version=expected)
            assert should_succeed, f"{self.model_state}->{target_state} should have been rejected"
            self.model_state = target_state
            self.model_version += 1
            self.valid += 1
        except (InvalidTransition, VersionConflict):
            assert not should_succeed, f"{self.model_state}->{target_state} should have been allowed"

    @invariant()
    def db_matches_model_and_audit_is_complete(self) -> None:
        if not hasattr(self, "topic_id"):
            return
        with _DB.session() as s:
            t = s.get(Topic, self.topic_id)
            assert t.status == self.model_state
            assert t.version == self.model_version
            n = s.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.entity_id == self.topic_id))
            assert n == self.valid + 1  # creation + one per valid transition
            last = s.scalar(
                select(AuditEvent)
                .where(AuditEvent.entity_id == self.topic_id)
                .order_by(AuditEvent.entity_version.desc())
                .limit(1)
            )
            assert last.to_state == self.model_state


TopicWorkflow.TestCase.settings = settings(
    max_examples=520, stateful_step_count=12, deadline=None, suppress_health_check=list(HealthCheck)
)
TestTopicWorkflow = TopicWorkflow.TestCase


def test_at_least_500_sequences_ran() -> None:
    assert RUNS["n"] >= 500, RUNS


def test_job_machine_has_no_path_from_terminal() -> None:
    for terminal in JOB.terminal:
        assert JOB.allowed(terminal) == frozenset()
