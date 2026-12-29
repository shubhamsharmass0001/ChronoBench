"""Cron expression parser aligned strictly with SPECIFICATION.md."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import CronError

MONTH_NAMES: dict[str, int] = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

WEEKDAY_NAMES: dict[str, int] = {
    "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6,
}

ALIASES: dict[str, tuple[str, bool]] = {
    "@yearly": ("0 0 1 1 *", False),
    "@annually": ("0 0 1 1 *", False),
    "@monthly": ("0 0 1 * *", False),
    "@weekly": ("0 0 * * 0", False),
    "@daily": ("0 0 * * *", False),
    "@midnight": ("0 0 * * *", False),
    "@hourly": ("0 * * * *", False),
    "@every_minute": ("* * * * *", False),
    "@every_second": ("* * * * * *", True),
}

_MAX_DAYS_PER_MONTH = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

WC_SECOND = tuple(range(0, 60))
WC_MINUTE = WC_SECOND
WC_HOUR = tuple(range(0, 24))
WC_DAY = tuple(range(1, 32))
WC_MONTH = tuple(range(0, 12))
WC_WEEKDAY = tuple(range(0, 7))
SINGLE_ZERO = (0,)
SINGLETONS = tuple((i,) for i in range(60))

_MAX_SAFE_INT = 1_000_000_000


@dataclass(frozen=True, slots=True)
class ParsedCron:
    second: tuple[int, ...]
    minute: tuple[int, ...]
    hour: tuple[int, ...]
    day: tuple[int, ...]
    month: tuple[int, ...]  # 0-indexed (0=Jan..11=Dec)
    weekday: tuple[int, ...]  # 0-indexed (0=Sun..6=Sat)
    second_is_wildcard: bool
    minute_is_wildcard: bool
    hour_is_wildcard: bool
    day_is_wildcard: bool
    month_is_wildcard: bool
    weekday_is_wildcard: bool
    has_seconds: bool


def _is_ascii_ws(ch: str) -> bool:
    code = ord(ch)
    return code == 32 or (9 <= code <= 13)


def _is_name_char(ch: str) -> bool:
    code = ord(ch)
    return (65 <= code <= 90) or (97 <= code <= 122)


def _is_digit(ch: str) -> bool:
    code = ord(ch)
    return 48 <= code <= 57


def _scan_tokens(s: str) -> list[str]:
    tokens: list[str] = []
    n = len(s)
    i = 0
    while i < n:
        while i < n and _is_ascii_ws(s[i]):
            i += 1
        if i >= n:
            break
        lo = i
        while i < n and not _is_ascii_ws(s[i]):
            i += 1
        tokens.append(s[lo:i])
    return tokens


def _parse_uint(s: str, start: int, hi: int) -> tuple[int, int] | None:
    val = 0
    i = start
    while i < hi and _is_digit(s[i]):
        d = ord(s[i]) - 48
        if val > _MAX_SAFE_INT:
            while i < hi and _is_digit(s[i]):
                i += 1
            return _MAX_SAFE_INT + 1, i
        val = val * 10 + d
        i += 1
    if i == start:
        return None
    return val, i


def _parse_field(
    s: str,
    min_val: int,
    max_val: int,
    names: dict[str, int] | None = None,
) -> tuple[int, ...] | None:
    hi = len(s)
    values: list[int] = []
    prev = -1
    needs_sort = False
    i = 0

    while i < hi:
        is_star = False
        is_range = False
        start = -1
        end = -1

        if s[i] == "*":
            is_star = True
            start = min_val
            end = max_val
            i += 1
        else:
            start_pos = i
            if _is_digit(s[i]):
                res = _parse_uint(s, i, hi)
                if res is None:
                    return None
                start, i = res
            elif _is_name_char(s[i]):
                name_start = i
                while i < hi and _is_name_char(s[i]):
                    i += 1
                mapped = names.get(s[name_start:i].lower()) if names is not None else None
                start = mapped if mapped is not None else -1
            else:
                return None

            if start < 0:
                return None

            if i < hi and s[i] == "-":
                is_range = True
                i += 1
                if i >= hi:
                    return None
                end_pos = i
                if _is_digit(s[i]):
                    res = _parse_uint(s, i, hi)
                    if res is None:
                        return None
                    end, i = res
                elif _is_name_char(s[i]):
                    name_start = i
                    while i < hi and _is_name_char(s[i]):
                        i += 1
                    mapped = names.get(s[name_start:i].lower()) if names is not None else None
                    end = mapped if mapped is not None else -1
                else:
                    return None

                if end < 0:
                    return None

                if max_val == 7:
                    if end == 0 and _is_name_char(s[end_pos]):
                        end = 7
                    if start == 0 and _is_name_char(s[start_pos]):
                        start = 7 if end == 7 else 0

                if start > end or start < min_val or end > max_val:
                    return None
            else:
                end = start
                if start < min_val or start > max_val:
                    return None

        step = 1
        has_step = False
        if i < hi and s[i] == "/":
            has_step = True
            i += 1
            if i >= hi:
                return None
            if _is_digit(s[i]):
                res = _parse_uint(s, i, hi)
                if res is None:
                    return None
                step, i = res
            elif _is_name_char(s[i]):
                name_start = i
                while i < hi and _is_name_char(s[i]):
                    i += 1
                mapped = names.get(s[name_start:i].lower()) if names is not None else None
                step = mapped if mapped is not None else -1
            else:
                return None

            if step <= 0:
                return None
            if not is_star and not is_range:
                end = max_val

        if has_step or is_star or is_range:
            v = start
            while v <= end:
                if v <= prev:
                    needs_sort = True
                prev = v
                values.append(v)
                v += step
        else:
            if start <= prev:
                needs_sort = True
            prev = start
            values.append(start)

        if i < hi:
            if s[i] == ",":
                i += 1
                if i >= hi:
                    return None
            else:
                return None

    if not values:
        return None
    if not needs_sort:
        return tuple(values)
    return tuple(sorted(set(values)))


def _normalize_weekday(raw: tuple[int, ...]) -> tuple[int, ...]:
    if 7 not in raw:
        return raw
    return tuple(sorted({0 if v == 7 else v for v in raw}))


def _has_valid_day_month(
    days: tuple[int, ...],
    months: tuple[int, ...],
    day_is_wildcard: bool,
    weekday_is_wildcard: bool,
) -> bool:
    if day_is_wildcard or len(months) == 12 or not weekday_is_wildcard:
        return True
    for m in months:
        max_d = _MAX_DAYS_PER_MONTH[m]
        for d in days:
            if d <= max_d:
                return True
    return False


def parse_raw(
    expression: str,
    *,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
) -> ParsedCron:
    if not isinstance(expression, str):
        raise CronError("EMPTY_EXPRESSION", f'Invalid cron expression: "{expression}"', str(expression))

    source = expression
    tokens = _scan_tokens(source)
    if not tokens:
        raise CronError("EMPTY_EXPRESSION", f'Invalid cron expression: "{expression}"', expression)

    if allow_aliases and len(tokens) == 1 and tokens[0].startswith("@"):
        alias_key = tokens[0].lower()
        alias_entry = ALIASES.get(alias_key)
        if alias_entry is None or (alias_entry[1] and not allow_seconds):
            raise CronError(
                "INVALID_ALIAS",
                f'Invalid cron expression: "{expression}" - unknown alias "{alias_key}"',
                expression,
            )
        source = alias_entry[0]
        tokens = _scan_tokens(source)

    count = len(tokens)
    has_seconds = allow_seconds and count == 6
    if count != 5 and not has_seconds:
        expected = "5 or 6" if allow_seconds else "5"
        raise CronError(
            "INVALID_FIELD_COUNT",
            f'Invalid cron expression: "{expression}" - field count (expected {expected}, got {count})',
            expression,
        )

    offset = 0
    second = SINGLE_ZERO
    second_is_wildcard = False

    if has_seconds:
        tok = tokens[0]
        second_is_wildcard = tok == "*"
        if second_is_wildcard:
            second = WC_SECOND
        else:
            parsed_sec = _parse_field(tok, 0, 59)
            if parsed_sec is None:
                raise CronError(
                    "INVALID_SECOND",
                    f'Invalid cron expression: "{expression}" - second',
                    expression,
                )
            second = parsed_sec
        offset = 1

    defs = (
        ("INVALID_MINUTE", "minute", 0, 59, None, WC_MINUTE),
        ("INVALID_HOUR", "hour", 0, 23, None, WC_HOUR),
        ("INVALID_DAY", "day", 1, 31, None, WC_DAY),
        ("INVALID_MONTH", "month", 1, 12, MONTH_NAMES, WC_MONTH),
        ("INVALID_WEEKDAY", "weekday", 0, 7, WEEKDAY_NAMES, WC_WEEKDAY),
    )

    fields: list[tuple[int, ...]] = []
    wildcards: list[bool] = []

    for idx, (code, label, min_v, max_v, names, wc_tuple) in enumerate(defs):
        tok = tokens[offset + idx]
        is_wild = tok == "*"
        wildcards.append(is_wild)
        if is_wild:
            fields.append(wc_tuple)
            continue

        # Fast path for pure ASCII digits
        if tok.isascii() and tok.isdigit():
            res = _parse_uint(tok, 0, len(tok))
            val = res[0] if res is not None else -1
            if val < min_v or val > max_v:
                raise CronError(code, f'Invalid cron expression: "{expression}" - {label}', expression)
            if idx == 3:
                fields.append(SINGLETONS[val - 1])
            elif idx == 4 and val == 7:
                fields.append(SINGLETONS[0])
            else:
                fields.append(SINGLETONS[val])
            continue

        parsed_field = _parse_field(tok, min_v, max_v, names)
        if parsed_field is None:
            raise CronError(code, f'Invalid cron expression: "{expression}" - {label}', expression)

        if idx == 3:
            parsed_field = tuple(v - 1 for v in parsed_field)
        elif idx == 4:
            parsed_field = _normalize_weekday(parsed_field)
        fields.append(parsed_field)

    parsed = ParsedCron(
        second=second,
        minute=fields[0],
        hour=fields[1],
        day=fields[2],
        month=fields[3],
        weekday=fields[4],
        second_is_wildcard=second_is_wildcard,
        minute_is_wildcard=wildcards[0],
        hour_is_wildcard=wildcards[1],
        day_is_wildcard=wildcards[2],
        month_is_wildcard=wildcards[3],
        weekday_is_wildcard=wildcards[4],
        has_seconds=has_seconds,
    )

    if not _has_valid_day_month(parsed.day, parsed.month, parsed.day_is_wildcard, parsed.weekday_is_wildcard):
        raise CronError(
            "IMPOSSIBLE_DATE",
            f'Invalid cron expression: "{expression}" - impossible day/month',
            expression,
        )

    return parsed
