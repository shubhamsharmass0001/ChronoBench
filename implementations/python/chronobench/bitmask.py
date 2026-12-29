"""Bitmask and Gregorian civil calendar primitives (Howard Hinnant)."""

from __future__ import annotations

_DAYS_IN_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def is_leap_year(year: int) -> bool:
    return (year % 4 == 0 and year % 100 != 0) or year % 400 == 0


def get_days_in_month(year: int, month0: int) -> int:
    if month0 == 1 and is_leap_year(year):
        return 29
    return _DAYS_IN_MONTH[month0]


def days_from_civil(year: int, month0: int, day: int) -> int:
    """Convert proleptic Gregorian date (0-indexed month) to epoch day (1970-01-01 = 0)."""
    m = month0 + 1
    y = year - 1 if m <= 2 else year
    era = y // 400
    yoe = y - era * 400
    mp = m - 3 if m > 2 else m + 9
    doy = (153 * mp + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(days: int) -> tuple[int, int, int]:
    """Convert epoch day to (year, month0, day) with 0-indexed month."""
    z = days + 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month0 = mp + 2 if mp < 10 else mp - 10
    year = y + (1 if month0 < 2 else 0)
    return year, month0, day


def weekday_from_days(days: int) -> int:
    """Weekday 0=Sun..6=Sat for epoch day (1970-01-01 = Thursday = 4)."""
    return (days + 4) % 7


def build_mask(values: tuple[int, ...] | list[int]) -> int:
    mask = 0
    for v in values:
        mask |= 1 << v
    return mask


def next_bit(mask: int, target: int, max_val: int) -> int:
    """First set bit >= target (<= max_val), or -1."""
    if target < 0:
        target = 0
    if target > max_val:
        return -1
    masked = mask >> target
    if masked == 0:
        return -1
    tz = (masked & -masked).bit_length() - 1
    res = target + tz
    return res if res <= max_val else -1


def prev_bit(mask: int, target: int) -> int:
    """Last set bit <= target, or -1."""
    if target < 0:
        return -1
    masked = mask & ((1 << (target + 1)) - 1)
    if masked == 0:
        return -1
    return masked.bit_length() - 1


def first_bit(mask: int) -> int:
    return (mask & -mask).bit_length() - 1


def last_bit(mask: int) -> int:
    return mask.bit_length() - 1
