"""Human-readable descriptions matching cron-fast and TypeScript."""

from __future__ import annotations

from .errors import CronError
from .parser import ParsedCron, parse_raw

_MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_WEEKDAY_NAMES = (
    "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday",
)
_ORDINAL = ("th", "st", "nd", "rd")


def _format_list(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} or {items[1]}"
    return f"{', '.join(items[:-1])}, or {items[-1]}"


def _detect_step(values: tuple[int, ...], min_v: int, max_v: int) -> int | None:
    if len(values) < 2:
        return None
    step = values[1] - values[0]
    if step <= 0:
        return None
    for i in range(len(values) - 1):
        if values[i + 1] - values[i] != step:
            return None
    if values[0] == min_v:
        expected_last = min_v + ((max_v - min_v) // step) * step
        if values[-1] == expected_last:
            return step
    return None


def _is_consecutive(values: tuple[int, ...]) -> bool:
    return len(values) >= 2 and all(values[i + 1] - values[i] == 1 for i in range(len(values) - 1))


def _detect_weekday_wrap(weekdays: tuple[int, ...]) -> int | None:
    if len(weekdays) < 3 or 0 not in weekdays:
        return None
    without_sun = [d for d in weekdays if d != 0]
    if not without_sun:
        return None
    min_w = min(without_sun)
    if min_w == 1:
        return None
    max_w = max(without_sun)
    if len(weekdays) != max_w - min_w + 2:
        return None
    if all(i in without_sun for i in range(min_w, max_w + 1)):
        return min_w
    return None


def _format_hour(hour: int) -> str:
    if hour == 0:
        return "12 AM"
    if hour == 12:
        return "12 PM"
    return f"{hour} AM" if hour < 12 else f"{hour - 12} PM"


def _format_time(hour: int, minute: int) -> str:
    h = 12 if hour == 0 else (hour - 12 if hour > 12 else hour)
    period = "AM" if hour < 12 else "PM"
    return f"{h}:{minute:02d} {period}"


def _format_ordinal(n: int) -> str:
    if 11 <= n <= 13:
        return f"{n}th"
    return f"{n}{_ORDINAL[n % 10] if n % 10 < 4 else 'th'}"


def _desc_minute(minutes: tuple[int, ...]) -> str:
    if len(minutes) == 60:
        return "Every minute"
    if len(minutes) == 1:
        return f"At minute {minutes[0]}"
    step = _detect_step(minutes, 0, 59)
    if step and minutes[0] == 0 and step > 1:
        return f"Every {step} minutes"
    if _is_consecutive(minutes) and len(minutes) > 2:
        return f"At minutes {minutes[0]}-{minutes[-1]}"
    return f"At minutes {_format_list([str(m) for m in minutes])}"


def _desc_hour(hours: tuple[int, ...]) -> str:
    if len(hours) == 1:
        return f"at {_format_hour(hours[0])}"
    step = _detect_step(hours, 0, 23)
    if step and hours[0] == 0 and len(hours) >= 4:
        return f"every {step} hours"
    if _is_consecutive(hours) and len(hours) > 2:
        return f"between {_format_hour(hours[0])} and {_format_hour(hours[-1])}"
    return f"at {_format_list([_format_hour(h) for h in hours])}"


def _desc_day(days: tuple[int, ...], is_wildcard: bool) -> str:
    if is_wildcard or len(days) == 31:
        return ""
    if len(days) == 1:
        return f"on the {_format_ordinal(days[0])}"
    step = _detect_step(days, 1, 31)
    if step and days[0] == 1 and len(days) >= 4:
        return f"every {step} days"
    if _is_consecutive(days) and len(days) > 1:
        return f"on the {_format_ordinal(days[0])} through {_format_ordinal(days[-1])}"
    return f"on the {_format_list([_format_ordinal(d) for d in days])}"


def _desc_weekday(weekdays: tuple[int, ...], is_wildcard: bool) -> str:
    if is_wildcard or len(weekdays) == 7:
        return ""
    if len(weekdays) == 1:
        return f"on {_WEEKDAY_NAMES[weekdays[0]]}s"
    if weekdays == (1, 2, 3, 4, 5):
        return "on weekdays"
    if weekdays == (0, 6):
        return "on weekends"
    wrap = _detect_weekday_wrap(weekdays)
    if wrap is not None:
        return f"on {_WEEKDAY_NAMES[wrap]} through Sunday"
    if _is_consecutive(weekdays):
        return f"on {_WEEKDAY_NAMES[weekdays[0]]} through {_WEEKDAY_NAMES[weekdays[-1]]}"
    return f"on {_format_list([f'{_WEEKDAY_NAMES[d]}s' for d in weekdays])}"


def _desc_month(months: tuple[int, ...]) -> str:
    if len(months) == 1:
        return f"in {_MONTH_NAMES[months[0]]}"
    step = _detect_step(months, 0, 11)
    if step and months[0] == 0 and len(months) >= 3:
        return f"every {step} months"
    if _is_consecutive(months) and len(months) > 1:
        return f"in {_MONTH_NAMES[months[0]]}-{_MONTH_NAMES[months[-1]]}"
    return f"in {_format_list([_MONTH_NAMES[m] for m in months])}"


def describe_parsed(parsed: ParsedCron) -> str:
    parts: list[str] = []
    if parsed.has_seconds:
        if len(parsed.second) == 60:
            parts.append("Every second")
        else:
            step = _detect_step(parsed.second, 0, 59)
            if step and parsed.second[0] == 0 and step > 1:
                parts.append(f"Every {step} seconds")
            elif len(parsed.second) == 1:
                if parsed.second[0] != 0:
                    parts.append(f"At second {parsed.second[0]}")
            else:
                parts.append(f"At seconds {_format_list([str(s) for s in parsed.second])}")

    has_specific = len(parsed.minute) == 1 and len(parsed.hour) == 1
    has_hour_step = len(parsed.hour) >= 2 and _detect_step(parsed.hour, 0, 23) is not None
    has_multi_specific = (
        len(parsed.minute) == 1 and 1 < len(parsed.hour) <= 5 and not has_hour_step
    )

    if has_specific and not has_hour_step:
        parts.append(f"At {_format_time(parsed.hour[0], parsed.minute[0])}")
    elif has_multi_specific:
        parts.append(f"At {_format_list([_format_time(h, parsed.minute[0]) for h in parsed.hour])}")
    elif len(parsed.minute) == 1 and parsed.minute[0] == 0 and len(parsed.hour) == 24:
        parts.append("Every hour")
    else:
        single_min_zero = len(parsed.minute) == 1 and parsed.minute[0] == 0
        if not (single_min_zero and has_hour_step):
            parts.append(_desc_minute(parsed.minute))
        if len(parsed.hour) < 24:
            parts.append(_desc_hour(parsed.hour))

    or_mode = not parsed.day_is_wildcard and not parsed.weekday_is_wildcard
    day_full = len(parsed.day) == 31
    wd_full = len(parsed.weekday) == 7
    every_day = or_mode and (day_full or wd_full) and not (day_full and wd_full)
    day_part = "every day" if every_day else _desc_day(parsed.day, parsed.day_is_wildcard)
    wd_part = "" if every_day else _desc_weekday(parsed.weekday, parsed.weekday_is_wildcard)
    month_part = _desc_month(parsed.month) if len(parsed.month) < 12 else None

    if day_part and wd_part:
        combined = f"{day_part} or {wd_part}"
        parts.append(f"{combined} {month_part}" if month_part else combined)
    elif day_part:
        parts.append(f"{day_part} {month_part}" if month_part else day_part)
    elif wd_part:
        parts.append(f"{wd_part} {month_part}" if month_part else wd_part)
    elif month_part:
        parts.append(month_part)

    return ", ".join(parts)


def describe(expression: str, *, allow_seconds: bool = False, allow_aliases: bool = False) -> str:
    try:
        return describe_parsed(
            parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases)
        )
    except CronError:
        return "Invalid cron expression"
