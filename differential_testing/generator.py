"""Deterministic test case generator for ChronoBench (10,000+ cases)."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

MONTH_NAMES = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
WEEKDAY_NAMES = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]

TIMEZONES = [
    None,
    "UTC",
    "Etc/UTC",
    "GMT",
    "Etc/GMT",
    "Etc/GMT+5",
    "America/New_York",
    "Europe/London",
    "Asia/Kolkata",
    "Asia/Kathmandu",
    "Pacific/Chatham",
    "Australia/Lord_Howe",
    "Asia/Tokyo",
]

BOUNDARY_TIMESTAMPS = [
    "2000-02-28T23:59:30Z",
    "2020-02-29T12:00:00Z",
    "2024-02-29T23:59:00Z",
    "2025-10-26T00:00:00Z",  # London fall-back before overlap
    "2025-10-26T00:45:00Z",  # London fall-back inside overlap
    "2025-11-02T04:59:00Z",  # NY fall-back before overlap
    "2025-11-02T06:00:00Z",  # NY fall-back second pass
    "2026-01-31T23:59:59Z",  # Month transition 31 -> 28
    "2026-02-28T23:59:00Z",  # Non-leap Feb end
    "2026-03-08T06:00:00Z",  # NY spring-forward pre-gap
    "2026-03-08T07:00:00Z",  # NY spring-forward post-gap
    "2026-03-29T00:30:00Z",  # London spring-forward pre-gap
    "2026-04-30T23:59:00Z",  # 30-day month end
    "2026-11-01T06:00:00Z",  # NY fall-back second pass
    "2026-12-31T23:59:30Z",  # Year boundary
    "2028-02-28T23:59:00Z",  # Leap year Feb end
    "2028-02-29T00:00:00Z",  # Leap day exact midnight
    "2096-03-01T00:00:00Z",  # Approaching non-leap century 2100
]

INVALID_EXPRESSIONS = [
    "",
    "   \t\n  ",
    "invalid",
    "*",
    "* * *",
    "* * * *",
    "* * * * * *",
    "60 0 1 1",  # field-count precedence over minute error
    "60 * * * *",
    "-1 * * * *",
    "* 24 * * *",
    "* * 0 * *",
    "* * 32 * *",
    "* * * 0 *",
    "* * * 13 *",
    "* * * * 8",
    "*/0 * * * *",
    "*/-5 * * * *",
    "*/abc * * * *",
    "5/ * * * *",
    "/5 * * * *",
    "50-10 * * * *",
    "1-5-10 * * * *",
    "0 0 31 2 *",
    "0 0 30 2 *",
    "0 0 31 4 *",
    "0 0 31 2,4,6,9,11 *",
    "0 0 * * 6-0",
    "0 0 * * 7-1",
    "0 0 * * FRI-TUE",
    "0 0 * * */SUN",
    "0 0 * */FOO *",
    "1,,3 * * * *",
    "1,2, * * * *",
    ",1,2 * * * *",
    "0 0 1 JANUARY *",
    "0 0 * * mond",
    "0 0 1 mon 0",
    "0 0 * * jan",
    "0 0\u00a00 1 0",
    "99999999999999999999 * * * *",
    "5x * * * *",
    "1.5 * * * *",
    "+5 * * * *",
    "5* * * * *",
    "0 70/10,5 * * *",
    "0 0-70 * * *",
    "@daily",
    "*/10,*/10,*/10," * 40 + "0 * * * *",
]


def _rand_field(rng: random.Random, lo: int, hi: int, names: list[str] | None = None) -> str:
    kind = rng.random()
    if kind < 0.30:
        return "*"
    if kind < 0.50:
        if names and rng.random() < 0.4:
            tok = rng.choice(names)
            return tok.upper() if rng.random() < 0.5 else tok
        return str(rng.randint(lo, hi))
    if kind < 0.68:
        a = rng.randint(lo, hi)
        b = rng.randint(a, hi)
        if names and rng.random() < 0.4:
            na = names[a % len(names)]
            nb = names[b % len(names)] if b < len(names) else "sun"
            if hi == 7 and b == 7:
                return f"{na}-sun"
            if a <= b and a < len(names) and b < len(names):
                return f"{na}-{nb}"
        return f"{a}-{b}"
    if kind < 0.84:
        step = rng.randint(1, max(2, (hi - lo + 1) // 2))
        if rng.random() < 0.6:
            return f"*/{step}"
        a = rng.randint(lo, hi)
        if rng.random() < 0.5:
            return f"{a}/{step}"
        b = rng.randint(a, hi)
        return f"{a}-{b}/{step}"
    # comma list (with possible duplicates)
    k = rng.randint(2, 5)
    parts = [str(rng.randint(lo, hi)) for _ in range(k)]
    return ",".join(parts)


def _rand_valid_5field(rng: random.Random) -> str:
    while True:
        m = _rand_field(rng, 0, 59)
        h = _rand_field(rng, 0, 23)
        d = _rand_field(rng, 1, 31)
        mo = _rand_field(rng, 1, 12, MONTH_NAMES)
        wd = _rand_field(rng, 0, 7, WEEKDAY_NAMES)
        # Avoid impossible day/month combos when weekday is wildcard (tested separately)
        if wd == "*" and mo in ("2", "feb") and d in ("30", "31"):
            continue
        return f"{m} {h} {d} {mo} {wd}"


def _rand_timestamp(rng: random.Random) -> str:
    if rng.random() < 0.25:
        return rng.choice(BOUNDARY_TIMESTAMPS)
    year = rng.randint(1998, 2035)
    month = rng.randint(1, 12)
    max_d = 29 if (month == 2 and ((year % 4 == 0 and year % 100 != 0) or year % 400 == 0)) else (
        28 if month == 2 else (30 if month in (4, 6, 9, 11) else 31)
    )
    day = rng.randint(1, max_d)
    hour = rng.randint(0, 23)
    minute = rng.randint(0, 59)
    sec = rng.choice([0, 0, 15, 30, 59])
    return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:{sec:02d}Z"


def generate_cases(count: int = 10_000, seed: int = 20261229) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    cases: list[dict[str, Any]] = []
    idx = 0

    # 1. Curated edge cases (always included first)
    curated_exprs = [
        "* * * * *",
        "*/15 * * * *",
        "0 9 * * 1-5",
        "0,15,30,45 9-17 * * mon-fri",
        "0 0 29 2 *",
        "0 0 31 2 1",
        "0 0 31 * *",
        "0 0 30 4,6,9,11 *",
        "30 1 * * *",
        "30 2 * * *",
        "0 0 * * MON-SUN",
        "0 0 * * sat-sun",
        "0 0 * * sun-sun",
        "0 0 * * SUN-MON",
        "0 0 * * mon-sun/2",
        "0 0 * */MAR *",
        "0 0 1 1 *",
        "59 23 31 12 *",
    ]
    for expr in curated_exprs:
        for ts in BOUNDARY_TIMESTAMPS[:8]:
            for tz in (None, "America/New_York", "Europe/London", "Asia/Kolkata", "Asia/Kathmandu"):
                cases.append(
                    {
                        "id": idx,
                        "expression": expr,
                        "timestamp": ts,
                        "timezone": tz,
                        "operation": "next",
                        "count": 1,
                        "options": {},
                    }
                )
                idx += 1

    # 2. All invalid expressions (validate + next)
    for bad in INVALID_EXPRESSIONS:
        cases.append(
            {
                "id": idx,
                "expression": bad,
                "timestamp": "2026-03-15T14:30:00Z",
                "timezone": "UTC",
                "operation": "validate",
                "count": 1,
                "options": {},
            }
        )
        idx += 1
        cases.append(
            {
                "id": idx,
                "expression": bad,
                "timestamp": "2026-03-15T14:30:00Z",
                "timezone": "UTC",
                "operation": "next",
                "count": 1,
                "options": {},
            }
        )
        idx += 1

    # 3. Invalid timezones
    for bad_tz in ("", "   ", "Invalid/Timezone", "Mars/Colony", "UTC+0"):
        cases.append(
            {
                "id": idx,
                "expression": "0 9 * * *",
                "timestamp": "2026-03-15T14:30:00Z",
                "timezone": bad_tz,
                "operation": "next",
                "count": 1,
                "options": {},
            }
        )
        idx += 1

    # 4. Extension cases (6-field seconds + @aliases)
    for expr in ("*/15 0 9 * * mon-fri", "30 15 10 * * *", "@daily", "@weekly", "@monthly", "@hourly", "@every_second"):
        cases.append(
            {
                "id": idx,
                "expression": expr,
                "timestamp": "2026-03-15T14:30:10Z",
                "timezone": rng.choice(["UTC", "Asia/Kolkata", "America/New_York"]),
                "operation": "next_n",
                "count": 3,
                "options": {"allowSeconds": True, "allowAliases": True},
            }
        )
        idx += 1

    # 5. Search exhaustion
    cases.append(
        {
            "id": idx,
            "expression": "0 0 29 2 *",
            "timestamp": "2026-03-01T00:00:00Z",
            "timezone": "UTC",
            "operation": "next",
            "count": 1,
            "options": {"maxIterations": 2},
        }
    )
    idx += 1

    # 6. Randomized fuzz cases up to `count`
    ops = ("next", "prev", "next_n", "prev_n", "match", "validate", "describe", "parse")
    op_weights = (0.30, 0.25, 0.12, 0.08, 0.10, 0.07, 0.05, 0.03)
    while idx < count:
        if rng.random() < 0.08:
            expr = rng.choice(INVALID_EXPRESSIONS)
        else:
            expr = _rand_valid_5field(rng)
        op = rng.choices(ops, weights=op_weights, k=1)[0]
        tz = rng.choice(TIMEZONES)
        ts = _rand_timestamp(rng)
        cnt = rng.randint(1, 5) if op in ("next_n", "prev_n") else 1
        cases.append(
            {
                "id": idx,
                "expression": expr,
                "timestamp": ts,
                "timezone": tz,
                "operation": op,
                "count": cnt,
                "options": {},
            }
        )
        idx += 1

    return cases[:count]


def write_jsonl(cases: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c) + "\n")


if __name__ == "__main__":
    out_path = Path("test_cases/generated_10k.jsonl")
    generated = generate_cases(10_000, seed=20261229)
    write_jsonl(generated, out_path)
    print(f"Generated {len(generated)} cases -> {out_path}")
