"""Composition root for persistence: imports every ORM model so metadata is complete.

Processes open the database through :func:`open_database` so foreign keys between modules
resolve. ``mediaforge.platform`` cannot import the domain modules itself (import-linter).
"""

from mediaforge.api.idempotency import IdempotencyRecord
from mediaforge.catalog.models import Brand, CapabilityProfile, DestinationAccount
from mediaforge.discovery.models import Evidence, ScoreCard, Topic, TopicSimilarity
from mediaforge.finance.models import Budget, BudgetReservation, CostEvent, KillSwitch
from mediaforge.identity.models import ApiCredential, Owner
from mediaforge.jobs.models import Job, JobStep
from mediaforge.platform.db import Base, Database
from mediaforge.workflow.models import AuditEvent

__all__ = [
    "ApiCredential",
    "AuditEvent",
    "Base",
    "Brand",
    "Budget",
    "BudgetReservation",
    "CapabilityProfile",
    "CostEvent",
    "DestinationAccount",
    "Evidence",
    "IdempotencyRecord",
    "Job",
    "JobStep",
    "KillSwitch",
    "Owner",
    "ScoreCard",
    "Topic",
    "TopicSimilarity",
    "open_database",
]


def open_database(url: str, *, echo: bool = False) -> Database:
    """Open a :class:`Database` with every model registered."""
    return Database(url, echo=echo)
