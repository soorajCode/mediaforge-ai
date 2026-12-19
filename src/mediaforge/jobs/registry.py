"""Job definitions: a job kind is an ordered list of steps (ADR-0003)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from mediaforge.jobs.context import StepContext

StepClass = Literal["pure", "idempotent_remote", "non_idempotent_remote"]
Handler = Callable[["StepContext"], dict[str, Any]]


@dataclass(frozen=True)
class StepDef:
    name: str
    handler: Handler
    step_class: StepClass
    max_attempts: int = 5


@dataclass(frozen=True)
class JobDef:
    kind: str
    steps: tuple[StepDef, ...]
    subject_type: str | None = None


REGISTRY: dict[str, JobDef] = {}


def register(job: JobDef) -> JobDef:
    if job.kind in REGISTRY and REGISTRY[job.kind] is not job:
        raise ValueError(f"Job kind {job.kind} already registered")
    REGISTRY[job.kind] = job
    return job


def get_job_def(kind: str) -> JobDef:
    from mediaforge.jobs import handlers  # noqa: F401  (registers built-in kinds)

    return REGISTRY[kind]
