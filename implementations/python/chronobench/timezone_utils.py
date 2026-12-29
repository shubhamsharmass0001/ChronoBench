"""Timezone conversion helpers backed by Python stdlib zoneinfo (PEP 615)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import CronError

ZERO_OFFSET_ZONES = frozenset({"UTC", "Etc/UTC", "GMT", "Etc/GMT"})
EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)
DAY_MS = 86_400_000


def is_zero_offset_timezone(tz: str) -> bool:
    return tz in ZERO_OFFSET_ZONES


@lru_cache(maxsize=256)
def get_zone_cached(tz: str) -> ZoneInfo:
    if not isinstance(tz, str) or not tz.strip():
        raise CronError("INVALID_TIMEZONE", f'Invalid timezone: "{tz}"')
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise CronError("INVALID_TIMEZONE", f'Invalid timezone: "{tz}"') from exc


def get_zone_baseline(tz: str) -> ZoneInfo:
    """Uncached ZoneInfo lookup for baseline benchmarking."""
    if not isinstance(tz, str) or not tz.strip():
        raise CronError("INVALID_TIMEZONE", f'Invalid timezone: "{tz}"')
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise CronError("INVALID_TIMEZONE", f'Invalid timezone: "{tz}"') from exc


def validate_timezone(tz: str) -> None:
    if tz in ZERO_OFFSET_ZONES:
        return
    get_zone_cached(tz)


def clear_timezone_cache() -> None:
    get_zone_cached.cache_clear()


def _utc_ms_to_wall_ms(utc_ms: int, zone: ZoneInfo) -> int:
    sec, ms = divmod(utc_ms, 1000)
    dt_utc = EPOCH_UTC + timedelta(seconds=sec, milliseconds=ms)
    local = dt_utc.astimezone(zone)
    # Construct wall-clock time as UTC epoch ms (ignore seconds' ms for cron precision)
    naive = local.replace(tzinfo=timezone.utc, microsecond=0)
    delta = naive - EPOCH_UTC
    return (delta.days * 86400 + delta.seconds) * 1000


def wall_clock_ms_cached(utc_ms: int, tz: str) -> int:
    if tz in ZERO_OFFSET_ZONES:
        return utc_ms
    return _utc_ms_to_wall_ms(utc_ms, get_zone_cached(tz))


def wall_clock_ms_baseline(utc_ms: int, tz: str) -> int:
    if tz in ZERO_OFFSET_ZONES:
        return utc_ms
    return _utc_ms_to_wall_ms(utc_ms, get_zone_baseline(tz))


def _local_wall_to_utc_ms(target_wall_ms: int, zone: ZoneInfo) -> int:
    sec = target_wall_ms // 1000
    wall_utc = EPOCH_UTC + timedelta(seconds=sec)
    # First check fold=0 (earlier pass during fall-back overlap)
    candidate0 = datetime(
        wall_utc.year,
        wall_utc.month,
        wall_utc.day,
        wall_utc.hour,
        wall_utc.minute,
        wall_utc.second,
        tzinfo=zone,
        fold=0,
    )
    utc0 = candidate0.astimezone(timezone.utc)
    roundtrip0 = utc0.astimezone(zone)
    if (
        roundtrip0.year == wall_utc.year
        and roundtrip0.month == wall_utc.month
        and roundtrip0.day == wall_utc.day
        and roundtrip0.hour == wall_utc.hour
        and roundtrip0.minute == wall_utc.minute
        and roundtrip0.second == wall_utc.second
    ):
        delta = utc0 - EPOCH_UTC
        return (delta.days * 86400 + delta.seconds) * 1000

    # Target wall time falls inside a DST spring-forward gap.
    # Match cron-fast / SPECIFICATION.md: advance +1 hour (or +30 min for Lord Howe).
    for jump_sec in (3600, 1800):
        shifted = wall_utc + timedelta(seconds=jump_sec)
        cand = datetime(
            shifted.year,
            shifted.month,
            shifted.day,
            shifted.hour,
            shifted.minute,
            shifted.second,
            tzinfo=zone,
            fold=0,
        )
        utc_s = cand.astimezone(timezone.utc)
        rt = utc_s.astimezone(zone)
        if (
            rt.year == shifted.year
            and rt.month == shifted.month
            and rt.day == shifted.day
            and rt.hour == shifted.hour
            and rt.minute == shifted.minute
            and rt.second == shifted.second
        ):
            delta = utc_s - EPOCH_UTC
            return (delta.days * 86400 + delta.seconds) * 1000

    # Final fallback: use utc0 directly.
    delta = utc0 - EPOCH_UTC
    return (delta.days * 86400 + delta.seconds) * 1000


def local_wall_to_utc_cached(target_wall_ms: int, tz: str) -> int:
    if tz in ZERO_OFFSET_ZONES:
        return target_wall_ms
    return _local_wall_to_utc_ms(target_wall_ms, get_zone_cached(tz))


def local_wall_to_utc_baseline(target_wall_ms: int, tz: str) -> int:
    if tz in ZERO_OFFSET_ZONES:
        return target_wall_ms
    return _local_wall_to_utc_ms(target_wall_ms, get_zone_baseline(tz))


def tz_offset_minutes_cached(utc_ms: int, tz: str) -> int:
    if tz in ZERO_OFFSET_ZONES:
        return 0
    return (wall_clock_ms_cached(utc_ms, tz) - utc_ms) // 60_000


def tz_offset_minutes_baseline(utc_ms: int, tz: str) -> int:
    if tz in ZERO_OFFSET_ZONES:
        return 0
    return (wall_clock_ms_baseline(utc_ms, tz) - utc_ms) // 60_000


def parse_iso_timestamp(value: str) -> int:
    """Parse an ISO 8601 timestamp string into UTC epoch milliseconds."""
    if not isinstance(value, str) or not value.strip():
        raise CronError("INVALID_TIMESTAMP", f'Invalid timestamp: "{value}"')
    norm = value.strip()
    if norm.endswith("Z") or norm.endswith("z"):
        norm = norm[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(norm)
    except ValueError as exc:
        raise CronError("INVALID_TIMESTAMP", f'Invalid timestamp: "{value}"') from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    delta = dt - EPOCH_UTC
    return delta.days * 86_400_000 + delta.seconds * 1000 + delta.microseconds // 1000


def datetime_to_utc_ms(dt: datetime) -> int:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    delta = dt - EPOCH_UTC
    return delta.days * 86_400_000 + delta.seconds * 1000 + delta.microseconds // 1000


def utc_ms_to_datetime(utc_ms: int) -> datetime:
    sec, ms = divmod(utc_ms, 1000)
    return EPOCH_UTC + timedelta(seconds=sec, milliseconds=ms)


def format_utc_iso(utc_ms: int) -> str:
    dt = utc_ms_to_datetime(utc_ms)
    ms = dt.microsecond // 1000
    # Handle negative years (proleptic Gregorian) cleanly with zero-padded 4+ digit year
    year_str = f"{dt.year:04d}" if dt.year >= 0 else f"-{-dt.year:06d}"
    return f"{year_str}-{dt.month:02d}-{dt.day:02d}T{dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}.{ms:03d}Z"
