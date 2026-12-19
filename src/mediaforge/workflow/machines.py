"""State machine definitions. Pure data, so they can be tested exhaustively."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StateMachine:
    name: str
    initial: str
    transitions: dict[str, frozenset[str]]

    @property
    def states(self) -> frozenset[str]:
        out = set(self.transitions)
        for targets in self.transitions.values():
            out |= targets
        return frozenset(out)

    @property
    def terminal(self) -> frozenset[str]:
        return frozenset(s for s in self.states if not self.transitions.get(s))

    def allowed(self, current: str) -> frozenset[str]:
        return self.transitions.get(current, frozenset())

    def can(self, current: str, target: str) -> bool:
        return target in self.allowed(current)


def _sm(name: str, initial: str, spec: dict[str, set[str]]) -> StateMachine:
    return StateMachine(name, initial, {k: frozenset(v) for k, v in spec.items()})


# Topic backlog lifecycle (Increment 1). "produced" is reached when a project is created (Increment 2).
TOPIC = _sm(
    "topic",
    "candidate",
    {
        "candidate": {"approved", "rejected", "duplicate", "archived"},
        "approved": {"candidate", "archived", "produced"},
        "rejected": {"candidate", "archived"},
        "duplicate": {"candidate", "archived"},
        "archived": {"candidate"},
        "produced": set(),
    },
)

# Job lifecycle (domain-model.md §4.3).
JOB = _sm(
    "job",
    "QUEUED",
    {
        "QUEUED": {"RUNNING", "CANCELED"},
        "RUNNING": {
            "WAITING_BUDGET",
            "WAITING_PROVIDER",
            "NEEDS_REVIEW",
            "SUCCEEDED",
            "FAILED",
            "CANCEL_REQUESTED",
        },
        "WAITING_BUDGET": {"RUNNING", "CANCELED"},
        "WAITING_PROVIDER": {"RUNNING", "CANCEL_REQUESTED", "FAILED"},
        "NEEDS_REVIEW": {"RUNNING", "CANCELED"},
        "CANCEL_REQUESTED": {"CANCELED", "SUCCEEDED", "FAILED"},
        "SUCCEEDED": set(),
        "FAILED": set(),
        "CANCELED": set(),
    },
)

# Job step lifecycle (internal to the runner).
STEP = _sm(
    "job_step",
    "pending",
    {
        "pending": {"running", "canceled"},
        "running": {"done", "retry_wait", "failed", "waiting_budget", "needs_review", "canceled", "running"},
        "retry_wait": {"running", "canceled", "failed"},
        "waiting_budget": {"pending", "canceled"},
        "needs_review": {"pending", "canceled"},
        "done": set(),
        "failed": set(),
        "canceled": set(),
    },
)

MACHINES = {m.name: m for m in (TOPIC, JOB, STEP)}
