"""Immutable bitmask-compiled cron expression with O(1) matching and jump search."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .bitmask import (
    build_mask,
    civil_from_days,
    first_bit,
    get_days_in_month,
    last_bit,
    next_bit,
    prev_bit,
    weekday_from_days,
)
from .describe import describe_parsed
from .errors import CronError
from .parser import ParsedCron
from .timezone_utils import (
    DAY_MS,
    datetime_to_utc_ms,
    is_zero_offset_timezone,
    local_wall_to_utc_cached,
    tz_offset_minutes_cached,
    utc_ms_to_datetime,
    validate_timezone,
    wall_clock_ms_cached,
)

DEFAULT_MAX_ITERATIONS = 1000
_MASK_32 = 0xFFFFFFFF


@dataclass(frozen=True, slots=True)
class CompiledCron:
    expression: str
    parsed: ParsedCron
    has_seconds: bool
    second_mask: int
    minute_mask: int
    hour_mask: int
    day_mask: int
    month_mask: int
    weekday_mask: int
    first_second: int
    last_second: int
    first_minute: int
    last_minute: int
    first_hour: int
    last_hour: int
    all_days: bool
    second_is_wildcard: bool
    minute_is_wildcard: bool
    hour_is_wildcard: bool
    day_is_wildcard: bool
    month_is_wildcard: bool
    weekday_is_wildcard: bool

    @classmethod
    def from_parsed(cls, expression: str, parsed: ParsedCron) -> CompiledCron:
        sm = build_mask(parsed.second)
        mm = build_mask(parsed.minute)
        hm = build_mask(parsed.hour)
        dm = build_mask(parsed.day)
        mom = build_mask(parsed.month)
        wm = build_mask(parsed.weekday)
        return cls(
            expression=expression,
            parsed=parsed,
            has_seconds=parsed.has_seconds,
            second_mask=sm,
            minute_mask=mm,
            hour_mask=hm,
            day_mask=dm,
            month_mask=mom,
            weekday_mask=wm,
            first_second=first_bit(sm),
            last_second=last_bit(sm),
            first_minute=first_bit(mm),
            last_minute=last_bit(mm),
            first_hour=first_bit(hm),
            last_hour=last_bit(hm),
            all_days=(
                parsed.day_is_wildcard and parsed.month_is_wildcard and parsed.weekday_is_wildcard
            ),
            second_is_wildcard=parsed.second_is_wildcard,
            minute_is_wildcard=parsed.minute_is_wildcard,
            hour_is_wildcard=parsed.hour_is_wildcard,
            day_is_wildcard=parsed.day_is_wildcard,
            month_is_wildcard=parsed.month_is_wildcard,
            weekday_is_wildcard=parsed.weekday_is_wildcard,
        )

    def matches_wall_ms(self, wall_ms: int) -> bool:
        days, tod_ms = divmod(wall_ms, DAY_MS)
        tod_sec = tod_ms // 1000
        s = tod_sec % 60
        tot_min = tod_sec // 60
        m = tot_min % 60
        h = tot_min // 60

        if self.has_seconds and not self.second_is_wildcard and not ((self.second_mask >> s) & 1):
            return False
        if not self.minute_is_wildcard and not ((self.minute_mask >> m) & 1):
            return False
        if not self.hour_is_wildcard and not ((self.hour_mask >> h) & 1):
            return False
        if self.all_days:
            return True

        _, month0, day = civil_from_days(days)
        if not self.month_is_wildcard and not ((self.month_mask >> month0) & 1):
            return False
        if self.day_is_wildcard and self.weekday_is_wildcard:
            return True
        if self.day_is_wildcard:
            return bool((self.weekday_mask >> weekday_from_days(days)) & 1)
        if self.weekday_is_wildcard:
            return bool((self.day_mask >> day) & 1)
        return bool(
            ((self.day_mask >> day) & 1) or ((self.weekday_mask >> weekday_from_days(days)) & 1)
        )

    def is_match_ms(self, utc_ms: int, tz: str | None = None) -> bool:
        if tz is not None:
            validate_timezone(tz)
            wall_ms = utc_ms if is_zero_offset_timezone(tz) else wall_clock_ms_cached(utc_ms, tz)
            return self.matches_wall_ms(wall_ms)
        return self.matches_wall_ms(utc_ms)

    def is_match(self, dt: datetime, tz: str | None = None) -> bool:
        return self.is_match_ms(datetime_to_utc_ms(dt), tz)

    def _find_day(self, start_days: int, forward: bool, max_iterations: int) -> int:
        days = start_days
        year, month0, day = civil_from_days(days)
        month_mask = self.month_mask
        day_mask = 0 if self.day_is_wildcard else self.day_mask
        weekday_mask = 0 if self.weekday_is_wildcard else self.weekday_mask
        any_day = _MASK_32 if (day_mask == 0 and weekday_mask == 0) else 0

        for _ in range(max_iterations):
            dim = get_days_in_month(year, month0)
            if day == 0:
                day = dim
            if (month_mask >> month0) & 1:
                bits = day_mask | any_day
                if weekday_mask != 0:
                    w1 = (days - day + 5) % 7
                    p = (((weekday_mask | (weekday_mask << 7)) >> w1) & 127) << 1
                    p |= p << 7
                    bits |= (p | (p << 14) | (p << 28)) & _MASK_32
                if forward:
                    bits &= (_MASK_32 << day) & _MASK_32
                else:
                    bits &= (_MASK_32 >> (31 - day)) & 0xFFFFFFFE
                if bits != 0:
                    d = ((bits & -bits).bit_length() - 1) if forward else (bits.bit_length() - 1)
                    if d <= dim:
                        return days + d - day

            if forward:
                days += dim - day + 1
                day = 1
                month0 += 1
                if month0 > 11:
                    month0 = 0
                    year += 1
            else:
                days -= day
                day = 0
                month0 -= 1
                if month0 < 0:
                    month0 = 11
                    year -= 1

        raise CronError(
            "SEARCH_EXHAUSTED",
            f'No match found for "{self.expression}" within iteration limit',
            self.expression,
        )

    def _find_wall_ms(self, start_wall_ms: int, forward: bool, max_iterations: int) -> int:
        first_h = self.first_hour if forward else self.last_hour
        first_m = self.first_minute if forward else self.last_minute
        first_s = self.first_second if forward else self.last_second

        days, tod_ms = divmod(start_wall_ms, DAY_MS)
        tod_sec = tod_ms // 1000
        s0 = tod_sec % 60
        tot_min = tod_sec // 60
        m0 = tot_min % 60
        h0 = tot_min // 60

        if self.hour_is_wildcard:
            h = h0
        elif forward:
            h = next_bit(self.hour_mask, h0, 23)
        else:
            h = prev_bit(self.hour_mask, h0)

        m = first_m
        s = first_s if self.has_seconds else 0

        if h == h0:
            if self.minute_is_wildcard:
                m = m0
            elif forward:
                m = next_bit(self.minute_mask, m0, 59)
            else:
                m = prev_bit(self.minute_mask, m0)

            if m == m0 and self.has_seconds:
                if self.second_is_wildcard:
                    s = s0
                elif forward:
                    s = next_bit(self.second_mask, s0, 59)
                else:
                    s = prev_bit(self.second_mask, s0)
                if s < 0:
                    s = first_s
                    m = (
                        next_bit(self.minute_mask, m0 + 1, 59)
                        if forward
                        else prev_bit(self.minute_mask, m0 - 1)
                    )
            elif m != m0 and self.has_seconds:
                s = first_s

            if m < 0:
                m = first_m
                s = first_s if self.has_seconds else 0
                h = (
                    next_bit(self.hour_mask, h0 + 1, 23)
                    if forward
                    else prev_bit(self.hour_mask, h0 - 1)
                )

        if h < 0:
            h = first_h
            m = first_m
            s = first_s if self.has_seconds else 0
            days += 1 if forward else -1

        if not self.all_days:
            found_days = self._find_day(days, forward, max_iterations)
            if found_days != days:
                days = found_days
                h = first_h
                m = first_m
                s = first_s if self.has_seconds else 0

        return days * DAY_MS + h * 3_600_000 + m * 60_000 + (s * 1000 if self.has_seconds else 0)

    def next_from_ms(
        self, from_ms: int, tz: str | None = None, max_iterations: int = DEFAULT_MAX_ITERATIONS
    ) -> int:
        use_tz = tz is not None and not is_zero_offset_timezone(tz)
        if tz is not None:
            validate_timezone(tz)
        step_ms = 1000 if self.has_seconds else 60_000
        base_ms = wall_clock_ms_cached(from_ms, tz) if use_tz else from_ms  # type: ignore[arg-type]
        start_wall_ms = (base_ms // step_ms) * step_ms + step_ms

        match_wall_ms = self._find_wall_ms(start_wall_ms, True, max_iterations)
        if not use_tz:
            return match_wall_ms

        result_utc_ms = local_wall_to_utc_cached(match_wall_ms, tz)  # type: ignore[arg-type]
        if result_utc_ms <= from_ms:
            shift_min = tz_offset_minutes_cached(result_utc_ms, tz) - tz_offset_minutes_cached(  # type: ignore[arg-type]
                result_utc_ms + DAY_MS, tz  # type: ignore[arg-type]
            )
            if shift_min > 0:
                second_pass = result_utc_ms + shift_min * 60_000
                if second_pass > from_ms and self.matches_wall_ms(
                    wall_clock_ms_cached(second_pass, tz)  # type: ignore[arg-type]
                ):
                    return second_pass
            return self.next_from_ms(from_ms + step_ms, tz, max_iterations)
        return result_utc_ms

    def prev_from_ms(
        self, from_ms: int, tz: str | None = None, max_iterations: int = DEFAULT_MAX_ITERATIONS
    ) -> int:
        use_tz = tz is not None and not is_zero_offset_timezone(tz)
        if tz is not None:
            validate_timezone(tz)
        step_ms = 1000 if self.has_seconds else 60_000
        base_ms = wall_clock_ms_cached(from_ms, tz) if use_tz else from_ms  # type: ignore[arg-type]
        start_wall_ms = (base_ms - step_ms) if (from_ms % step_ms == 0) else (base_ms // step_ms) * step_ms

        match_wall_ms = self._find_wall_ms(start_wall_ms, False, max_iterations)
        if not use_tz:
            return match_wall_ms

        result_utc_ms = local_wall_to_utc_cached(match_wall_ms, tz)  # type: ignore[arg-type]
        if result_utc_ms >= from_ms:
            prev_wall = self._find_wall_ms(match_wall_ms - step_ms, False, max_iterations)
            return local_wall_to_utc_cached(prev_wall, tz)  # type: ignore[arg-type]
        return result_utc_ms

    def next_runs_ms(
        self,
        count: int,
        from_ms: int,
        tz: str | None = None,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
    ) -> list[int]:
        if count <= 0:
            return []
        if tz is not None:
            validate_timezone(tz)
        use_tz = tz is not None and not is_zero_offset_timezone(tz)
        step_ms = 1000 if self.has_seconds else 60_000
        out: list[int] = []
        if not use_tz:
            cursor = (from_ms // step_ms) * step_ms + step_ms
            for _ in range(count):
                match = self._find_wall_ms(cursor, True, max_iterations)
                out.append(match)
                cursor = match + step_ms
            return out

        current = from_ms
        for _ in range(count):
            nxt = self.next_from_ms(current, tz, max_iterations)
            out.append(nxt)
            current = nxt
        return out

    def prev_runs_ms(
        self,
        count: int,
        from_ms: int,
        tz: str | None = None,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
    ) -> list[int]:
        if count <= 0:
            return []
        if tz is not None:
            validate_timezone(tz)
        use_tz = tz is not None and not is_zero_offset_timezone(tz)
        step_ms = 1000 if self.has_seconds else 60_000
        out: list[int] = []
        if not use_tz:
            cursor = (from_ms - step_ms) if (from_ms % step_ms == 0) else (from_ms // step_ms) * step_ms
            for _ in range(count):
                match = self._find_wall_ms(cursor, False, max_iterations)
                out.append(match)
                cursor = match - step_ms
            return out

        current = from_ms
        for _ in range(count):
            prv = self.prev_from_ms(current, tz, max_iterations)
            out.append(prv)
            current = prv
        return out

    def next_run(
        self,
        from_dt: datetime | None = None,
        tz: str | None = None,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
    ) -> datetime:
        ms = datetime_to_utc_ms(from_dt or datetime.now(timezone.utc))
        return utc_ms_to_datetime(self.next_from_ms(ms, tz, max_iterations))

    def previous_run(
        self,
        from_dt: datetime | None = None,
        tz: str | None = None,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
    ) -> datetime:
        ms = datetime_to_utc_ms(from_dt or datetime.now(timezone.utc))
        return utc_ms_to_datetime(self.prev_from_ms(ms, tz, max_iterations))

    def next_runs(
        self,
        count: int,
        from_dt: datetime | None = None,
        tz: str | None = None,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
    ) -> list[datetime]:
        ms = datetime_to_utc_ms(from_dt or datetime.now(timezone.utc))
        return [utc_ms_to_datetime(v) for v in self.next_runs_ms(count, ms, tz, max_iterations)]

    def previous_runs(
        self,
        count: int,
        from_dt: datetime | None = None,
        tz: str | None = None,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
    ) -> list[datetime]:
        ms = datetime_to_utc_ms(from_dt or datetime.now(timezone.utc))
        return [utc_ms_to_datetime(v) for v in self.prev_runs_ms(count, ms, tz, max_iterations)]

    def describe(self) -> str:
        return describe_parsed(self.parsed)
