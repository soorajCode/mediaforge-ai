"""Money as integer minor units. Conversions round *up* so estimates stay conservative."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

MINOR_UNITS = {"INR": 100, "USD": 100, "EUR": 100}


@dataclass(frozen=True)
class Money:
    amount_minor: int
    currency: str

    def __post_init__(self) -> None:
        if self.currency not in MINOR_UNITS:
            raise ValueError(f"Unsupported currency {self.currency}")
        if self.amount_minor < 0:
            raise ValueError("Money cannot be negative")

    def __add__(self, other: Money) -> Money:
        if other.currency != self.currency:
            raise ValueError("Currency mismatch")
        return Money(self.amount_minor + other.amount_minor, self.currency)

    @classmethod
    def of(cls, amount: str | Decimal | int, currency: str) -> Money:
        minor = (Decimal(str(amount)) * MINOR_UNITS[currency]).to_integral_value(rounding=ROUND_CEILING)
        return cls(int(minor), currency)

    def as_dict(self) -> dict[str, int | str]:
        return {"amount_minor": self.amount_minor, "currency": self.currency}


@dataclass(frozen=True)
class FxPolicy:
    """Converts foreign provider prices to the reporting currency, with a tax/FX overhead factor."""

    reporting_currency: str
    usd_rate: Decimal
    overhead: Decimal

    def to_reporting(self, m: Money) -> tuple[Money, Decimal]:
        if m.currency == self.reporting_currency:
            return m, Decimal(1)
        if m.currency != "USD" or self.reporting_currency != "INR":
            raise ValueError(f"No FX rate for {m.currency}->{self.reporting_currency}")
        rate = self.usd_rate * self.overhead
        minor = (Decimal(m.amount_minor) * rate).to_integral_value(rounding=ROUND_CEILING)
        return Money(int(minor), self.reporting_currency), rate
