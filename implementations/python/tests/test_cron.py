"""Comprehensive Pytest + Hypothesis test suite for ChronoBench Python."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from chronobench import (
    BatchTask,
    CronError,
    batch_evaluate_parallel,
    batch_evaluate_sequential,
    clear_cache,
    compile_cron,
    configure_cache,
    describe,
    get_cache_stats,
    is_match,
    is_valid,
    next_run,
    next_run_baseline,
    next_runs,
    parse,
    previous_run,
    previous_run_baseline,
    previous_runs,
)


@pytest.fixture(autouse=True)
def _reset_cache() -> None:
    clear_cache()
    configure_cache(1024)


def test_parse_wildcards_and_bounds() -> None:
    p = parse("* * * * *")
    assert len(p.minute) == 60
    assert len(p.hour) == 24
    assert len(p.day) == 31
    assert len(p.month) == 12
    assert len(p.weekday) == 7
    assert p.day_is_wildcard is True
    assert p.weekday_is_wildcard is True
    assert parse("0 0 1-31 1 0").day_is_wildcard is False
    assert parse("0 0 */1 * *").day_is_wildcard is False


def test_weekday_promotion_and_names() -> None:
    assert parse("0 0 * * MON-SUN").weekday == (0, 1, 2, 3, 4, 5, 6)
    assert parse("0 0 * * sat-sun").weekday == (0, 6)
    assert parse("0 0 * * sun-sun").weekday == (0,)
    assert parse("0 0 * * SUN-MON").weekday == (0, 1)
    assert parse("0 0 * * mon-sun/2").weekday == (0, 1, 3, 5)
    assert parse("0 0 * */MAR *").month == (0, 3, 6, 9)
    with pytest.raises(CronError):
        parse("* * * * 6-0")
    with pytest.raises(CronError):
        parse("* * * * FRI-TUE")
    with pytest.raises(CronError):
        parse("* * * * */SUN")


def test_error_precedence_and_overflow() -> None:
    with pytest.raises(CronError) as exc_info:
        parse("60 0 1 1")
    assert exc_info.value.code == "INVALID_FIELD_COUNT"

    with pytest.raises(CronError) as exc_info2:
        parse("99999999999999999999 * * * *")
    assert exc_info2.value.code == "INVALID_MINUTE"

    with pytest.raises(CronError):
        parse("0 0\u00a00 1 0")
    with pytest.raises(CronError):
        parse("0 0 31 2 *")
    # OR semantics allow Feb 31 when weekday is restricted
    parse("0 0 31 2 1")
    parse("0 0 29 2 *")


def test_extensions_seconds_and_aliases() -> None:
    with pytest.raises(CronError):
        parse("@daily")
    assert parse("@daily", allow_aliases=True).hour == (0,)
    assert len(parse("@every_second", allow_aliases=True, allow_seconds=True).second) == 60
    with pytest.raises(CronError):
        parse("@every_second", allow_aliases=True, allow_seconds=False)
    p6 = parse("*/15 0 9 * * mon-fri", allow_seconds=True)
    assert p6.has_seconds is True
    assert p6.second == (0, 15, 30, 45)


def test_leap_years_and_timezones() -> None:
    assert next_run("0 9 29 2 *", from_dt=datetime(2026, 3, 1, tzinfo=timezone.utc)).isoformat() == (
        "2028-02-29T09:00:00+00:00"
    )
    assert next_run("0 9 29 2 *", from_dt=datetime(2096, 3, 1, tzinfo=timezone.utc)).isoformat() == (
        "2104-02-29T09:00:00+00:00"
    )
    assert (
        next_run(
            "0 9 * * *",
            from_dt=datetime(2026, 3, 15, tzinfo=timezone.utc),
            timezone="Asia/Kolkata",
        ).isoformat()
        == "2026-03-15T03:30:00+00:00"
    )
    assert (
        next_run(
            "0 9 * * *",
            from_dt=datetime(2026, 3, 15, tzinfo=timezone.utc),
            timezone="Asia/Kathmandu",
        ).isoformat()
        == "2026-03-15T03:15:00+00:00"
    )


def test_dst_gap_and_overlap() -> None:
    # Spring-forward gap: 2026-03-08 02:30 NY -> 03:30 EDT = 07:30Z
    assert (
        next_run(
            "30 2 * * *",
            from_dt=datetime(2026, 3, 8, 6, 0, tzinfo=timezone.utc),
            timezone="America/New_York",
        ).isoformat()
        == "2026-03-08T07:30:00+00:00"
    )
    # Fall-back overlap first pass (London)
    assert (
        next_run(
            "30 1 * * *",
            from_dt=datetime(2025, 10, 26, 0, 0, tzinfo=timezone.utc),
            timezone="Europe/London",
        ).isoformat()
        == "2025-10-26T00:30:00+00:00"
    )
    # Fall-back overlap second pass when already inside overlap (NY)
    assert (
        next_run(
            "30 1 * * *",
            from_dt=datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc),
            timezone="America/New_York",
        ).isoformat()
        == "2026-11-01T06:30:00+00:00"
    )
    with pytest.raises(CronError) as exc_info:
        next_run("0 9 * * *", from_dt=datetime(2026, 3, 15, tzinfo=timezone.utc), timezone="Mars/Colony")
    assert exc_info.value.code == "INVALID_TIMEZONE"


def test_cache_search_exhaustion_describe_and_batch() -> None:
    configure_cache(2)
    assert is_valid("0 9 * * *")
    assert is_valid("0 9 * * *")
    assert is_valid("0 10 * * *")
    assert is_valid("0 11 * * *")
    st = get_cache_stats()
    assert st.size == 2
    assert st.hits == 1
    assert st.evictions == 1

    clear_cache()
    assert is_valid("@daily", allow_aliases=True)
    assert not is_valid("@daily", allow_aliases=False)

    with pytest.raises(CronError) as exc_info:
        next_run("0 0 29 2 *", from_dt=datetime(2026, 3, 1, tzinfo=timezone.utc), max_iterations=2)
    assert exc_info.value.code == "SEARCH_EXHAUSTED"

    assert describe("*/5 * * * *") == "Every 5 minutes"
    assert describe("0 9 * * 1-5") == "At 9:00 AM, on weekdays"
    assert describe("invalid") == "Invalid cron expression"

    tasks = [
        BatchTask(
            expression="*/5 * * * *" if i % 2 == 0 else "0 9 * * 1-5",
            operation="next",
            timestamp="2026-03-15T14:30:00Z",
            timezone="UTC",
        )
        for i in range(120)
    ]
    assert batch_evaluate_parallel(tasks, max_workers=4) == batch_evaluate_sequential(tasks)


def test_baseline_matches_optimized() -> None:
    from_dt = datetime(2026, 1, 15, 12, 34, 56, tzinfo=timezone.utc)
    for expr in ("* * * * *", "*/15 * * * *", "0 9 * * 1-5", "0 0 31 * *", "0 0 29 2 *", "0 0 15 1,6,12 1"):
        assert next_run(expr, from_dt=from_dt) == next_run_baseline(expr, from_dt=from_dt)
        assert previous_run(expr, from_dt=from_dt) == previous_run_baseline(expr, from_dt=from_dt)
        assert next_run(expr, from_dt=from_dt, timezone="America/New_York") == next_run_baseline(
            expr, from_dt=from_dt, tz="America/New_York"
        )


VALID_EXPRS = st.sampled_from(
    [
        "* * * * *",
        "*/5 * * * *",
        "0 9 * * 1-5",
        "0,15,30,45 9-17 * * mon-fri",
        "0 0 1 * *",
        "0 0 29 2 *",
        "0 12 15 1,6,12 1",
    ]
)


@given(expr=VALID_EXPRS, epoch=st.integers(min_value=946684800, max_value=2051222400))
@settings(max_examples=100, deadline=None)
def test_property_next_and_prev_invariants(expr: str, epoch: int) -> None:
    from_dt = datetime.fromtimestamp(epoch, tz=timezone.utc)
    compiled = compile_cron(expr)
    nxt = compiled.next_runs(5, from_dt=from_dt)
    assert len(nxt) == 5
    for i, r in enumerate(nxt):
        assert r > from_dt
        assert compiled.is_match(r)
        if i > 0:
            assert r > nxt[i - 1]

    prv = previous_runs(expr, 5, from_dt=from_dt)
    prv_uncached = previous_runs(expr, 5, from_dt=from_dt, use_cache=False)
    assert prv == prv_uncached
    for i, r in enumerate(prv):
        assert r < from_dt
        assert is_match(expr, r)
        if i > 0:
            assert r < prv[i - 1]


@given(bad=st.text(min_size=0, max_size=40))
@settings(max_examples=100, deadline=None)
def test_property_arbitrary_text_terminates_safely(bad: str) -> None:
    res = is_valid(bad)
    assert isinstance(res, bool)


def test_equivalent_expressions_match() -> None:
    from_dt = datetime(2026, 5, 10, 8, 15, tzinfo=timezone.utc)
    pairs = [
        ("0 9 * * mon-fri", "0 9 * * 1-5"),
        ("0 0 * * 7", "0 0 * * 0"),
        ("0 0 1 jan,jun,dec *", "0 0 1 1,6,12 *"),
        ("*/15 * * * *", "0,15,30,45 * * * *"),
    ]
    for a, b in pairs:
        assert next_runs(a, 5, from_dt=from_dt) == next_runs(b, 5, from_dt=from_dt)
        assert previous_runs(a, 5, from_dt=from_dt) == previous_runs(b, 5, from_dt=from_dt)
