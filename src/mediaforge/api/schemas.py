"""Public DTOs for /api/v1. Separate from ORM models so internals never leak (BR §8.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Platform = Literal["youtube", "instagram", "facebook", "pinterest", "linkedin", "threads", "x", "generic"]
Quality = Literal["actual", "estimated", "manual"]
EvidenceKind = Literal["wikipedia_pageviews", "youtube_competition", "manual", "llm_estimate"]
Component = Literal[
    "demand", "evergreen", "audience_fit", "competitive_gap", "originality", "visual_suitability", "cost_efficiency"
]
TopicStatus = Literal["candidate", "approved", "rejected", "duplicate", "archived", "produced"]
JobStatus = Literal[
    "QUEUED",
    "RUNNING",
    "WAITING_BUDGET",
    "WAITING_PROVIDER",
    "NEEDS_REVIEW",
    "CANCEL_REQUESTED",
    "SUCCEEDED",
    "FAILED",
    "CANCELED",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Money(Strict):
    amount_minor: int = Field(ge=0, description="Integer minor units (paise, cents)")
    currency: str = Field(pattern="^[A-Z]{3}$")


class PageInfo(BaseModel):
    next_cursor: str | None


class Problem(BaseModel):
    type: str
    title: str
    status: int
    detail: str | None = None
    code: str
    retryable: bool = False
    instance: str | None = None
    errors: list[dict[str, Any]] | None = None
    extra: dict[str, Any] | None = None


# ---- brands ----


class ScoreWeights(Strict):
    demand: float | None = Field(default=None, ge=0)
    evergreen: float | None = Field(default=None, ge=0)
    audience_fit: float | None = Field(default=None, ge=0)
    competitive_gap: float | None = Field(default=None, ge=0)
    originality: float | None = Field(default=None, ge=0)
    visual_suitability: float | None = Field(default=None, ge=0)
    cost_efficiency: float | None = Field(default=None, ge=0)


class BrandCreate(Strict):
    name: str = Field(min_length=1, max_length=200)
    niche: str = Field(min_length=1, max_length=2000)
    audience: str = Field(min_length=1, max_length=2000)
    languages: list[str] = Field(min_length=1, max_length=20)
    pillars: list[str] = Field(default_factory=list, max_length=50)
    tone: str | None = Field(default=None, max_length=2000)
    timezone: str = "Asia/Kolkata"
    editorial_policy: str | None = Field(default=None, max_length=10000)
    score_weights: ScoreWeights | None = None


class Brand(BaseModel):
    id: str
    name: str
    niche: str
    audience: str
    languages: list[str]
    pillars: list[str]
    tone: str | None
    timezone: str
    editorial_policy: str | None
    score_weights: dict[str, float]
    paused: bool
    created_at: datetime


class BrandPage(BaseModel):
    items: list[Brand]
    page: PageInfo


class DestinationAccountCreate(Strict):
    platform: Platform
    handle: str = Field(min_length=1, max_length=200)
    connection_mode: Literal["manual", "api"] = "manual"


class CapabilityProfileRef(BaseModel):
    id: str
    version: str
    verified_at: datetime
    stale: bool


class DestinationAccount(BaseModel):
    id: str
    brand_id: str
    platform: str
    handle: str
    connection_mode: str
    connection_health: str
    paused: bool
    capability_profile: CapabilityProfileRef | None


class CapabilityProfile(BaseModel):
    id: str
    platform: str
    version: str
    verified_at: datetime
    verified_by: str
    doc_urls: list[str]
    spec: dict[str, Any]
    notes: str | None
    stale: bool


# ---- topics ----


class EvidenceIn(Strict):
    kind: EvidenceKind
    component: Component | None = None
    value: float | None = Field(default=None, description="Null means unknown; never substituted with zero")
    unit: str | None = Field(default=None, max_length=40)
    window: str | None = Field(default=None, max_length=60)
    source_url: str | None = Field(default=None, max_length=1000)
    quality: Quality
    note: str | None = Field(default=None, max_length=2000)


class EvidenceOut(BaseModel):
    id: str
    kind: str
    component: str | None
    value: float | None
    unit: str | None
    window: str | None
    source_url: str | None
    quality: str
    note: str | None
    observed_at: datetime


class ScoreCard(BaseModel):
    id: str
    weights: dict[str, float]
    components: dict[str, float | None]
    component_sources: dict[str, str]
    total: float
    coverage: float
    effective_total: float
    explanation: str
    override_total: float | None
    override_reason: str | None
    override_by: str | None
    created_at: datetime


class SimilarTopic(BaseModel):
    topic_id: str
    similarity: float
    match: Literal["exact", "near_exact", "semantic"]


class TopicCreate(Strict):
    title: str = Field(min_length=3, max_length=300)
    angle: str | None = Field(default=None, max_length=2000)
    pillar: str | None = Field(default=None, max_length=120)
    evidence: list[EvidenceIn] = Field(default_factory=list, max_length=50)


class Topic(BaseModel):
    id: str
    brand_id: str
    title: str
    angle: str | None
    pillar: str | None
    origin: str
    status: TopicStatus
    version: int
    duplicate_of_id: str | None
    score: ScoreCard | None
    similar_topics: list[SimilarTopic]
    allowed_transitions: list[str]
    created_at: datetime


class TopicDetail(Topic):
    evidence: list[EvidenceOut]


class TopicPage(BaseModel):
    items: list[Topic]
    page: PageInfo


class ScoreOverride(Strict):
    total: float | None = Field(ge=0, le=100, description="Null clears the override")
    reason: str = Field(min_length=5, max_length=2000)


class EvidenceAdd(Strict):
    items: list[EvidenceIn] = Field(min_length=1, max_length=50)


class TopicTransition(Strict):
    to: Literal["candidate", "approved", "rejected", "duplicate", "archived"]
    expected_version: int = Field(ge=0)
    reason: str | None = Field(default=None, max_length=2000)


class AngleJobCreate(Strict):
    count: int = Field(default=5, ge=1, le=15)


class SignalJobCreate(Strict):
    wikipedia_article: str | None = Field(default=None, max_length=300)


# ---- jobs ----


class JobStage(BaseModel):
    name: str
    status: str
    attempts: int
    error: dict[str, Any] | None


class Job(BaseModel):
    id: str
    kind: str
    status: JobStatus
    status_url: str
    subject_type: str | None
    subject_id: str | None
    stages: list[JobStage]
    result: dict[str, Any] | None
    error: dict[str, Any] | None
    simulated: bool
    allowed_actions: list[str]
    correlation_id: str
    created_at: datetime
    updated_at: datetime


class JobPage(BaseModel):
    items: list[Job]
    page: PageInfo


class JobResume(Strict):
    reason: str = Field(min_length=5, max_length=2000)


# ---- finance ----


class BudgetSet(Strict):
    scope_type: Literal["global", "brand"]
    scope_id: str | None = None
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    cap: Money


class BudgetOut(BaseModel):
    id: str
    scope_type: str
    scope_id: str | None
    period: str
    cap: Money
    used: Money
    remaining: Money


class KillSwitchSet(Strict):
    scope_type: Literal["global", "brand"]
    scope_id: str | None = None
    enabled: bool
    reason: str | None = Field(default=None, max_length=1000)


class KillSwitchOut(BaseModel):
    scope_type: str
    scope_id: str | None
    enabled: bool
    reason: str | None
    updated_at: datetime


class UsageLine(BaseModel):
    capability: str
    provider: str
    cost: Money


class Usage(BaseModel):
    period: str
    scope_type: str
    cap: Money
    settled: Money
    held: Money
    remaining: Money
    simulated_settled: Money
    kill_switch: bool
    by_capability: list[UsageLine]


class AuditEventOut(BaseModel):
    id: str
    entity_type: str
    entity_id: str
    from_state: str | None
    to_state: str
    entity_version: int
    actor: str
    reason: str | None
    correlation_id: str | None
    at: datetime


class Health(BaseModel):
    status: Literal["ok"]
    mode: str
    version: str
