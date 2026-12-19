"""What a step handler can use. Paid calls go through :meth:`StepContext.paid_llm_call` only."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import httpx
from sqlalchemy.orm import Session

from mediaforge.finance import service as finance
from mediaforge.finance.service import SpendScope
from mediaforge.jobs.models import Job, JobStep
from mediaforge.media.ports import (
    Embedder,
    LLMProvider,
    LLMRequest,
    LLMResult,
    RetryableProviderError,
)
from mediaforge.platform.config import Settings
from mediaforge.platform.db import Database
from mediaforge.platform.money import FxPolicy, Money


class NeedsReview(Exception):
    """The outcome of a non-idempotent remote call is uncertain; a human must decide (no blind retry)."""


class Canceled(Exception):
    pass


class LeaseLost(Exception):
    pass


@dataclass
class Services:
    settings: Settings
    llm: LLMProvider
    embedder: Embedder
    semantic_threshold: float
    http: httpx.Client
    fx: FxPolicy = field(init=False)

    def __post_init__(self) -> None:
        self.fx = FxPolicy(
            self.settings.reporting_currency, self.settings.fx_usd_inr, self.settings.foreign_cost_overhead
        )


def fault_point(settings: Settings, name: str) -> None:
    """Test seam for crash-recovery tests: hard-exit the process at a named point."""
    if settings.fault_injection and settings.fault_injection == name:
        os._exit(137)


class StepContext:
    def __init__(
        self,
        db: Database,
        services: Services,
        job: Job,
        step: JobStep,
        worker_id: str,
        previous: dict[str, dict[str, Any]],
    ) -> None:
        self.db = db
        self.services = services
        self.settings = services.settings
        self.job_id = job.id
        self.owner_id = job.owner_id
        self.kind = job.kind
        self.payload: dict[str, Any] = dict(job.payload)
        self.correlation_id = job.correlation_id
        self.step_id = step.id
        self.step_name = step.name
        self.step_class = step.step_class
        self.checkpoint: dict[str, Any] = dict(step.checkpoint or {})
        self.worker_id = worker_id
        self.previous = previous  # outputs of completed earlier steps, by step name

    @property
    def actor(self) -> str:
        return f"worker:{self.worker_id}"

    # -- persistence helpers ---------------------------------------------------------------------------

    def load_step(self, s: Session) -> JobStep:
        step = s.get(JobStep, self.step_id)
        if step is None or step.lease_owner != self.worker_id:
            raise LeaseLost(f"Step {self.step_id} is no longer leased by {self.worker_id}")
        return step

    def write_checkpoint(self, s: Session, **data: Any) -> None:
        step = self.load_step(s)
        merged = {**(step.checkpoint or {}), **data}
        step.checkpoint = merged
        self.checkpoint = merged

    def save(self, **data: Any) -> None:
        with self.db.session() as s:
            self.write_checkpoint(s, **data)

    def check_cancel(self) -> None:
        with self.db.session() as s:
            job = s.get(Job, self.job_id)
            if job is not None and job.status == "CANCEL_REQUESTED":
                raise Canceled()

    def fault(self, name: str) -> None:
        fault_point(self.settings, f"{name}:{self.kind}.{self.step_name}")

    # -- paid calls (ADR-0009) -------------------------------------------------------------------------

    def paid_llm_call(self, req: LLMRequest, scope: SpendScope) -> LLMResult:
        """estimate -> reserve -> mark submitting -> call -> settle + checkpoint (one transaction)."""
        ck = self.checkpoint
        if "llm_result" in ck:
            r = ck["llm_result"]
            return LLMResult(
                r["text"],
                r["input_tokens"],
                r["output_tokens"],
                Money(r["cost_minor"], r["cost_currency"]),
                r["provider"],
                r["model"],
                r["simulated"],
            )
        llm = self.services.llm
        group = f"{self.job_id}:{self.step_name}"
        idem = ck.get("idem_key") or f"mf-{group}"
        if ck.get("phase") == "submitting" and not llm.supports_idempotency:
            raise NeedsReview(
                f"Previous attempt of {self.step_name} may have reached {llm.id} and been charged; "
                "provider has no idempotency support, so the platform will not retry automatically."
            )
        tz = self.settings.timezone
        with self.db.session() as s:
            finance.reserve(s, scope, llm.estimate(req), group, self.services.fx, tz)
            self.write_checkpoint(s, phase="submitting", idem_key=idem, provider=llm.id)
        self.check_cancel()
        try:
            result = llm.complete(req, idem)
        except RetryableProviderError as e:
            if not getattr(e, "uncertain", False):
                self.save(phase="definite_failure")  # provider answered with an error: nothing charged
            raise
        self.fault("crash_after_submit")
        with self.db.session() as s:
            finance.settle(
                s,
                scope,
                group,
                result.cost,
                self.services.fx,
                tz,
                provider=result.provider,
                capability="llm",
                units=f"{result.input_tokens}+{result.output_tokens} tokens",
                simulated=result.simulated,
            )
            self.write_checkpoint(
                s,
                phase="done",
                llm_result={
                    "text": result.text,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "cost_minor": result.cost.amount_minor,
                    "cost_currency": result.cost.currency,
                    "provider": result.provider,
                    "model": result.model,
                    "simulated": result.simulated,
                },
            )
        return result
