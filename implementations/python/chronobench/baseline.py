"""Baseline (unoptimized) Python cron implementation for fair benchmarking."""

from __future__ import annotations

from datetime import datetime, timezone

from .bitmask import civil_from_days, days_from_civil, get_days_in_month, weekday_from_days
from .errors import CronError
from .parser import ParsedCron, parse_raw
from .timezone_utils import (
    DAY_MS,
    datetime_to_utc_ms,
    is_zero_offset_timezone,
    local_wall_to_utc_baseline,
    tz_offset_minutes_baseline,
    utc_ms_to_datetime,
    wall_clock_ms_baseline,
)

DEFAULT_MAX_ITERATIONS = 1000


def _linear_in(seq: tuple[int, ...], val: int) -> bool:
    for item in seq:
        if item == val:
            return True
    return False


def _linear_seek(seq: tuple[int, ...], target: int, forward: bool) -> int:
    if forward:
        for item in seq:
            if item >= target:
                return item
    else:
        for item in reversed(seq):
            if item <= target:
                return item
    return -1


def _matches_day_baseline(parsed: ParsedCron, day: int, weekday: int) -> bool:
    if parsed.day_is_wildcard and parsed.weekday_is_wildcard:
        return True
    if parsed.day_is_wildcard:
        return _linear_in(parsed.weekday, weekday)
    if parsed.weekday_is_wildcard:
        return _linear_in(parsed.day, day)
    return _linear_in(parsed.day, day) or _linear_in(parsed.weekday, weekday)


def _matches_wall_baseline(parsed: ParsedCron, wall_ms: int) -> bool:
    days, tod_ms = divmod(wall_ms, DAY_MS)
    tod_sec = tod_ms // 1000
    s = tod_sec % 60
    tot_min = tod_sec // 60
    m = tot_min % 60
    h = tot_min // 60
    if parsed.has_seconds and not parsed.second_is_wildcard and not _linear_in(parsed.second, s):
        return False
    if not parsed.minute_is_wildcard and not _linear_in(parsed.minute, m):
        return False
    if not parsed.hour_is_wildcard and not _linear_in(parsed.hour, h):
        return False
    _, month0, day = civil_from_days(days)
    if not parsed.month_is_wildcard and not _linear_in(parsed.month, month0):
        return False
    return _matches_day_baseline(parsed, day, weekday_from_days(days))


def _find_wall_baseline(
    parsed: ParsedCron, expression: str, start_wall_ms: int, forward: bool, max_iterations: int
) -> int:
    days, tod_ms = divmod(start_wall_ms, DAY_MS)
    tod_sec = tod_ms // 1000
    s = tod_sec % 60
    tot_min = tod_sec // 60
    m = tot_min % 60
    h = tot_min // 60
    year, month0, day = civil_from_days(days)

    first_h = parsed.hour[0] if forward else parsed.hour[-1]
    first_m = parsed.minute[0] if forward else parsed.minute[-1]
    first_s = parsed.second[0] if forward else parsed.second[-1]

    month_steps = 0
    while month_steps < max_iterations:
        if not parsed.month_is_wildcard and not _linear_in(parsed.month, month0):
            if forward:
                month0 += 1
                if month0 > 11:
                    month0 = 0
                    year += 1
                day = 1
            else:
                month0 -= 1
                if month0 < 0:
                    month0 = 11
                    year -= 1
                day = get_days_in_month(year, month0)
            h, m, s = first_h, first_m, (first_s if parsed.has_seconds else 0)
            month_steps += 1
            continue

        dim = get_days_in_month(year, month0)
        cur_days = days_from_civil(year, month0, day)
        if not _matches_day_baseline(parsed, day, weekday_from_days(cur_days)):
            if forward:
                if day < dim:
                    day += 1
                else:
                    day = 1
                    month0 += 1
                    if month0 > 11:
                        month0 = 0
                        year += 1
                    month_steps += 1
            else:
                if day > 1:
                    day -= 1
                else:
                    month0 -= 1
                    if month0 < 0:
                        month0 = 11
                        year -= 1
                    day = get_days_in_month(year, month0)
                    month_steps += 1
            h, m, s = first_h, first_m, (first_s if parsed.has_seconds else 0)
            continue

        nh = _linear_seek(parsed.hour, h, forward)
        if nh < 0:
            if forward:
                if day < dim:
                    day += 1
                else:
                    day = 1
                    month0 += 1
                    if month0 > 11:
                        month0 = 0
                        year += 1
                    month_steps += 1
            else:
                if day > 1:
                    day -= 1
                else:
                    month0 -= 1
                    if month0 < 0:
                        month0 = 11
                        year -= 1
                    day = get_days_in_month(year, month0)
                    month_steps += 1
            h, m, s = first_h, first_m, (first_s if parsed.has_seconds else 0)
            continue

        if nh != h:
            h, m, s = nh, first_m, (first_s if parsed.has_seconds else 0)

        nm = _linear_seek(parsed.minute, m, forward)
        if nm < 0:
            next_h = _linear_seek(parsed.hour, h + 1 if forward else h - 1, forward)
            if next_h < 0:
                if forward:
                    if day < dim:
                        day += 1
                    else:
                        day = 1
                        month0 += 1
                        if month0 > 11:
                            month0 = 0
                            year += 1
                        month_steps += 1
                else:
                    if day > 1:
                        day -= 1
                    else:
                        month0 -= 1
                        if month0 < 0:
                            month0 = 11
                            year -= 1
                        day = get_days_in_month(year, month0)
                        month_steps += 1
                h, m, s = first_h, first_m, (first_s if parsed.has_seconds else 0)
            else:
                h, m, s = next_h, first_m, (first_s if parsed.has_seconds else 0)
            continue

        if nm != m:
            m, s = nm, (first_s if parsed.has_seconds else 0)

        if parsed.has_seconds:
            ns = _linear_seek(parsed.second, s, forward)
            if ns < 0:
                next_m = _linear_seek(parsed.minute, m + 1 if forward else m - 1, forward)
                if next_m < 0:
                    next_h = _linear_seek(parsed.hour, h + 1 if forward else h - 1, forward)
                    if next_h < 0:
                        if forward:
                            if day < dim:
                                day += 1
                            else:
                                day = 1
                                month0 += 1
                                if month0 > 11:
                                    month0 = 0
                                    year += 1
                                month_steps += 1
                        else:
                            if day > 1:
                                day -= 1
                            else:
                                month0 -= 1
                                if month0 < 0:
                                    month0 = 11
                                    year -= 1
                                day = get_days_in_month(year, month0)
                                month_steps += 1
                        h, m, s = first_h, first_m, first_s
                    else:
                        h, m, s = next_h, first_m, first_s
                else:
                    m, s = next_m, first_s
                continue
            s = ns
        else:
            s = 0

        return cur_days * DAY_MS + h * 3_600_000 + m * 60_000 + s * 1000

    raise CronError("SEARCH_EXHAUSTED", f'No match found for "{expression}" within iteration limit', expression)


def parse_baseline(
    expression: str, *, allow_seconds: bool = False, allow_aliases: bool = False
) -> ParsedCron:
    return parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases)


def is_valid_baseline(
    expression: str, *, allow_seconds: bool = False, allow_aliases: bool = False
) -> bool:
    try:
        parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases)
        return True
    except Exception:
        return False


def is_match_baseline_ms(
    expression: str,
    utc_ms: int,
    tz: str | None = None,
    *,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
) -> bool:
    parsed = parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases)
    wall_ms = (
        wall_clock_ms_baseline(utc_ms, tz)
        if tz is not None and not is_zero_offset_timezone(tz)
        else utc_ms
    )
    return _matches_wall_baseline(parsed, wall_ms)


def next_run_baseline_ms(
    expression: str,
    from_ms: int,
    tz: str | None = None,
    *,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
) -> int:
    parsed = parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases)
    use_tz = tz is not None and not is_zero_offset_timezone(tz)
    step_ms = 1000 if parsed.has_seconds else 60_000
    base_ms = wall_clock_ms_baseline(from_ms, tz) if use_tz else from_ms  # type: ignore[arg-type]
    start_wall = (base_ms // step_ms) * step_ms + step_ms
    match_wall = _find_wall_baseline(parsed, expression, start_wall, True, max_iterations)
    if not use_tz:
        return match_wall
    utc_ms = local_wall_to_utc_baseline(match_wall, tz)  # type: ignore[arg-type]
    if utc_ms <= from_ms:
        shift_min = tz_offset_minutes_baseline(utc_ms, tz) - tz_offset_minutes_baseline(  # type: ignore[arg-type]
            utc_ms + DAY_MS, tz  # type: ignore[arg-type]
        )
        if shift_min > 0:
            cand = utc_ms + shift_min * 60_000
            if cand > from_ms and _matches_wall_baseline(parsed, wall_clock_ms_baseline(cand, tz)):  # type: ignore[arg-type]
                return cand
        return next_run_baseline_ms(
            expression,
            from_ms + step_ms,
            tz,
            allow_seconds=allow_seconds,
            allow_aliases=allow_aliases,
            max_iterations=max_iterations,
        )
    return utc_ms


def prev_run_baseline_ms(
    expression: str,
    from_ms: int,
    tz: str | None = None,
    *,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
) -> int:
    parsed = parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases)
    use_tz = tz is not None and not is_zero_offset_timezone(tz)
    step_ms = 1000 if parsed.has_seconds else 60_000
    base_ms = wall_clock_ms_baseline(from_ms, tz) if use_tz else from_ms  # type: ignore[arg-type]
    start_wall = (base_ms - step_ms) if (from_ms % step_ms == 0) else (base_ms // step_ms) * step_ms
    match_wall = _find_wall_baseline(parsed, expression, start_wall, False, max_iterations)
    if not use_tz:
        return match_wall
    utc_ms = local_wall_to_utc_baseline(match_wall, tz)  # type: ignore[arg-type]
    if utc_ms >= from_ms:
        earlier = _find_wall_baseline(parsed, expression, match_wall - step_ms, False, max_iterations)
        return local_wall_to_utc_baseline(earlier, tz)  # type: ignore[arg-type]
    return utc_ms


def next_run_baseline(
    expression: str,
    from_dt: datetime | None = None,
    tz: str | None = None,
    **kwargs: object,
) -> datetime:
    ms = datetime_to_utc_ms(from_dt or datetime.now(timezone.utc))
    return utc_ms_to_datetime(next_run_baseline_ms(expression, ms, tz, **kwargs))  # type: ignore[arg-type]


def previous_run_baseline(
    expression: str,
    from_dt: datetime | None = None,
    tz: str | None = None,
    **kwargs: object,
) -> datetime:
    ms = datetime_to_utc_ms(from_dt or datetime.now(timezone.utc))
    return utc_ms_to_datetime(prev_run_baseline_ms(expression, ms, tz, **kwargs))  # type: ignore[arg-type]
