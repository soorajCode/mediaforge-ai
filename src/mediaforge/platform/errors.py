"""Domain errors carry a stable machine code and HTTP status so the API can map them to problem+json."""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    code = "DOMAIN_ERROR"
    status = 400
    title = "Request could not be processed"
    retryable = False

    def __init__(self, detail: str, **extra: Any) -> None:
        super().__init__(detail)
        self.detail = detail
        self.extra = extra


class NotFound(DomainError):
    code, status, title = "NOT_FOUND", 404, "Resource not found"


class InvalidTransition(DomainError):
    code, status, title = "INVALID_TRANSITION", 409, "State transition not allowed"


class VersionConflict(DomainError):
    code, status, title = "VERSION_CONFLICT", 409, "Resource was modified concurrently"


class ValidationFailed(DomainError):
    code, status, title = "VALIDATION_FAILED", 422, "Validation failed"


class BudgetDenied(DomainError):
    code, status, title = "BUDGET_EXCEEDED", 402, "Budget does not allow this spend"


class KillSwitchActive(BudgetDenied):
    code, title = "KILL_SWITCH_ACTIVE", "Spending is paused by a kill switch"


class NoBudgetConfigured(BudgetDenied):
    code, title = "NO_BUDGET", "No budget configured for this period"


class IdempotencyMismatch(DomainError):
    code, status, title = "IDEMPOTENCY_MISMATCH", 409, "Idempotency key reused with a different request"


class Unauthorized(DomainError):
    code, status, title = "UNAUTHORIZED", 401, "Authentication required"


class CapabilityUnsupported(DomainError):
    code, status, title = "CAPABILITY_UNSUPPORTED", 422, "Capability not supported"
