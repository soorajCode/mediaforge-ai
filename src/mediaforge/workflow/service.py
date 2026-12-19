"""The only place where entity status changes (BR §8: unified state-transition service).

A test (tests/unit/test_architecture_rules.py) fails if ``.status =`` is assigned anywhere else.
"""

from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy.orm import Session

from mediaforge.platform.errors import InvalidTransition, VersionConflict
from mediaforge.workflow.machines import StateMachine
from mediaforge.workflow.models import AuditEvent


class Stateful(Protocol):
    id: str
    owner_id: str
    status: str
    version: int


def transition(
    session: Session,
    entity: Stateful,
    machine: StateMachine,
    to: str,
    *,
    actor: str,
    reason: str | None = None,
    evidence: dict[str, Any] | None = None,
    correlation_id: str | None = None,
    expected_version: int | None = None,
) -> AuditEvent:
    """Validate and apply a transition, bump the version and write exactly one audit event."""
    current = entity.status
    if expected_version is not None and expected_version != entity.version:
        raise VersionConflict(f"{machine.name} {entity.id} is at version {entity.version}, expected {expected_version}")
    if not machine.can(current, to):
        raise InvalidTransition(
            f"{machine.name} cannot go from {current} to {to}",
            allowed=sorted(machine.allowed(current)),
        )
    entity.status = to
    entity.version = (entity.version or 0) + 1
    event = AuditEvent(
        owner_id=entity.owner_id,
        entity_type=machine.name,
        entity_id=entity.id,
        from_state=current,
        to_state=to,
        entity_version=entity.version,
        actor=actor,
        reason=reason,
        evidence=evidence or {},
        correlation_id=correlation_id,
    )
    session.add(event)
    return event


def record_creation(
    session: Session, entity: Stateful, machine: StateMachine, *, actor: str, correlation_id: str | None = None
) -> AuditEvent:
    """Audit the initial state of a newly created entity."""
    event = AuditEvent(
        owner_id=entity.owner_id,
        entity_type=machine.name,
        entity_id=entity.id,
        from_state=None,
        to_state=entity.status,
        entity_version=entity.version or 0,
        actor=actor,
        correlation_id=correlation_id,
    )
    session.add(event)
    return event
