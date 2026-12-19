from decimal import Decimal

import pytest

from mediaforge.platform.money import FxPolicy, Money
from mediaforge.platform.text import normalize_title


def test_money_rounds_up_and_rejects_negative():
    assert Money.of("0.001", "USD").amount_minor == 1
    with pytest.raises(ValueError):
        Money(-1, "INR")
    with pytest.raises(ValueError):
        Money(1, "XYZ")


def test_fx_conservative_conversion():
    fx = FxPolicy("INR", Decimal("92.1"), Decimal("1.2"))
    inr, rate = fx.to_reporting(Money(100, "USD"))  # $1.00
    assert rate == Decimal("110.52")
    assert inr == Money(11052, "INR")
    same, r = fx.to_reporting(Money(5, "INR"))
    assert same == Money(5, "INR")
    assert r == 1


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("How a Turbocharger Works", "turbochargers explained"),
        ("Why do jet engines have giant fans?", "jet engine giant fan"),
    ],
)
def test_normalize_title_equivalence(a, b):
    assert normalize_title(a) == normalize_title(b)
