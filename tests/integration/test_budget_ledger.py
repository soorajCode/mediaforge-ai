"""Acceptance criterion 1.6: reservations never exceed the cap under concurrency; kill switch blocks all."""

from __future__ import annotations

import multiprocessing as mp
import threading
from decimal import Decimal

import pytest

from mediaforge.finance import service as fin
from mediaforge.finance.service import SpendScope
from mediaforge.models import open_database
from mediaforge.platform.clock import budget_period, utcnow
from mediaforge.platform.db import Database
from mediaforge.platform.errors import BudgetDenied, KillSwitchActive, NoBudgetConfigured
from mediaforge.platform.money import FxPolicy, Money

FX = FxPolicy("INR", Decimal("92.1"), Decimal("1.2"))
TZ = "Asia/Kolkata"


def _period() -> str:
    return budget_period(utcnow(), TZ)


def _setup(db: Database, owner_id: str, cap_inr: int = 50) -> None:
    with db.session() as s:
        fin.set_budget(s, owner_id, "global", None, _period(), Money.of(cap_inr, "INR"))


def _try_reserve(db: Database, owner_id: str, key: str, amount_minor: int) -> bool:
    try:
        with db.session() as s:
            fin.reserve(s, SpendScope(owner_id), Money(amount_minor, "INR"), key, FX, TZ)
        return True
    except BudgetDenied:
        return False


def test_no_budget_means_no_spend(db, owner):
    with pytest.raises(NoBudgetConfigured), db.session() as s:
        fin.reserve(s, SpendScope(owner.owner_id), Money(1, "INR"), "g1", FX, TZ)


def test_concurrent_threads_never_exceed_cap(db, owner, db_url_kind):
    _setup(db, owner.owner_id, cap_inr=50)  # 5000 paise
    results: list[bool] = []
    lock = threading.Lock()

    def go(i: int) -> None:
        ok = _try_reserve(db, owner.owner_id, f"t{i}", 150)
        with lock:
            results.append(ok)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(results) == 5000 // 150  # 33
    with db.session() as s:
        b = fin.list_budgets(s, owner.owner_id)[0]
        assert fin.used_minor(s, b.id) <= b.cap_minor


def _proc_worker(url: str, owner_id: str, start: int, n: int, q: mp.Queue) -> None:  # type: ignore[type-arg]
    db = open_database(url)
    ok = sum(_try_reserve(db, owner_id, f"p{start + i}", 150) for i in range(n))
    q.put(ok)
    db.dispose()


@pytest.mark.slow
def test_concurrent_processes_never_exceed_cap(db, owner, settings):
    _setup(db, owner.owner_id, cap_inr=50)
    ctx = mp.get_context("spawn")
    q: mp.Queue = ctx.Queue()  # type: ignore[type-arg]
    procs = [
        ctx.Process(target=_proc_worker, args=(settings.resolved_database_url, owner.owner_id, i * 20, 20, q))
        for i in range(4)
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join(60)
    total = sum(q.get(timeout=5) for _ in procs)
    assert total == 33


def test_brand_budget_also_enforced(db, owner):
    from mediaforge.catalog.service import create_brand

    with db.session() as s:
        b = create_brand(s, owner.owner_id, name="B", niche="n", audience="a", languages=["en"])
        fin.set_budget(s, owner.owner_id, "global", None, _period(), Money.of(100, "INR"))
        fin.set_budget(s, owner.owner_id, "brand", b.id, _period(), Money.of(10, "INR"))
        brand_id = b.id
    with db.session() as s:
        fin.reserve(s, SpendScope(owner.owner_id, brand_id), Money(900, "INR"), "a", FX, TZ)
    with pytest.raises(BudgetDenied), db.session() as s:
        fin.reserve(s, SpendScope(owner.owner_id, brand_id), Money(200, "INR"), "b", FX, TZ)


def test_kill_switch_blocks_everything(db, owner):
    _setup(db, owner.owner_id, 1000)
    with db.session() as s:
        fin.set_kill_switch(s, owner.owner_id, "global", None, True, "test")
    with pytest.raises(KillSwitchActive), db.session() as s:
        fin.reserve(s, SpendScope(owner.owner_id), Money(1, "INR"), "k", FX, TZ)
    with db.session() as s:
        fin.set_kill_switch(s, owner.owner_id, "global", None, False, None)
    assert _try_reserve(db, owner.owner_id, "k2", 1)


def test_reserve_settle_release_lifecycle(db, owner):
    _setup(db, owner.owner_id, 100)
    scope = SpendScope(owner.owner_id)
    with db.session() as s:
        r = fin.reserve(s, scope, Money(10, "USD"), "life", FX, TZ)  # $0.10 -> 1106 paise (ceil)
        assert r.amount == Money(1106, "INR")
    with db.session() as s:  # retried step reuses its hold (idempotent)
        assert fin.reserve(s, scope, Money(10, "USD"), "life", FX, TZ).amount.amount_minor == 1106
    with db.session() as s:
        ev = fin.settle(s, scope, "life", Money(5, "USD"), FX, TZ, provider="mock", capability="llm")
        assert ev.amount_minor == 553
        assert ev.original_currency == "USD"
        assert ev.fx_rate == "110.52"
        again = fin.settle(s, scope, "life", Money(5, "USD"), FX, TZ, provider="mock", capability="llm")
        assert again.id == ev.id
    with db.session() as s:
        u = fin.usage(s, owner.owner_id, _period())
        assert u["settled"]["amount_minor"] == 553
        assert u["held"]["amount_minor"] == 0
        fin.reserve(s, scope, Money(100, "INR"), "rel", FX, TZ)
    with db.session() as s:
        assert fin.release(s, "rel") == 1
        assert fin.usage(s, owner.owner_id, _period())["held"]["amount_minor"] == 0


def test_overage_is_recorded(db, owner):
    _setup(db, owner.owner_id, 100)
    scope = SpendScope(owner.owner_id)
    with db.session() as s:
        fin.reserve(s, scope, Money(100, "INR"), "o", FX, TZ)
    with db.session() as s:
        ev = fin.settle(s, scope, "o", Money(300, "INR"), FX, TZ, provider="p", capability="llm")
        assert ev.note
        assert "exceeded estimate" in ev.note
