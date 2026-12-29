import { parseRaw } from "./parser.js";
import type { ParseOptions, ParsedCron } from "./types.js";

const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
] as const;

const WEEKDAY_NAMES = [
  "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday",
] as const;

const ORDINAL_SUFFIXES = ["th", "st", "nd", "rd"] as const;

export function describeParsed(parsed: ParsedCron): string {
  const parts: string[] = [];

  if (parsed.hasSeconds) {
    if (parsed.second.length === 60) {
      parts.push("Every second");
    } else {
      const secStep = detectStep(parsed.second, 0, 59);
      if (secStep && parsed.second[0] === 0 && secStep > 1) {
        parts.push(`Every ${secStep} seconds`);
      } else if (parsed.second.length === 1) {
        if (parsed.second[0] !== 0) parts.push(`At second ${parsed.second[0]}`);
      } else {
        parts.push(`At seconds ${formatStringList(parsed.second.map(String))}`);
      }
    }
  }

  const hasSpecificTime = parsed.minute.length === 1 && parsed.hour.length === 1;
  const hasHourStep = parsed.hour.length >= 2 && detectStep(parsed.hour, 0, 23) !== null;
  const hasMultipleSpecificTimes =
    parsed.minute.length === 1 && parsed.hour.length > 1 && parsed.hour.length <= 5 && !hasHourStep;

  if (hasSpecificTime && !hasHourStep) {
    parts.push(`At ${formatTime(parsed.hour[0]!, parsed.minute[0]!)}`);
  } else if (hasMultipleSpecificTimes) {
    parts.push(`At ${formatStringList(parsed.hour.map((h) => formatTime(h, parsed.minute[0]!)))}`);
  } else if (parsed.minute.length === 1 && parsed.minute[0] === 0 && parsed.hour.length === 24) {
    parts.push("Every hour");
  } else {
    const singleMinuteZero = parsed.minute.length === 1 && parsed.minute[0] === 0;
    if (!(singleMinuteZero && hasHourStep)) {
      parts.push(describeMinute(parsed.minute));
    }
    if (parsed.hour.length < 24) {
      parts.push(describeHour(parsed.hour));
    }
  }

  const orMode = !parsed.dayIsWildcard && !parsed.weekdayIsWildcard;
  const dayFull = parsed.day.length === 31;
  const weekdayFull = parsed.weekday.length === 7;
  const everyDay = orMode && (dayFull || weekdayFull) && !(dayFull && weekdayFull);
  const dayPart = everyDay ? "every day" : describeDay(parsed.day, parsed.dayIsWildcard);
  const weekdayPart = everyDay ? "" : describeWeekday(parsed.weekday, parsed.weekdayIsWildcard);
  const monthPart = parsed.month.length < 12 ? describeMonth(parsed.month) : null;

  if (dayPart && weekdayPart) {
    const combined = `${dayPart} or ${weekdayPart}`;
    parts.push(monthPart ? `${combined} ${monthPart}` : combined);
  } else if (dayPart) {
    parts.push(monthPart ? `${dayPart} ${monthPart}` : dayPart);
  } else if (weekdayPart) {
    parts.push(monthPart ? `${weekdayPart} ${monthPart}` : weekdayPart);
  } else if (monthPart) {
    parts.push(monthPart);
  }

  return parts.join(", ");
}

export function describe(expression: string, options?: ParseOptions): string {
  try {
    return describeParsed(parseRaw(expression, options));
  } catch {
    return "Invalid cron expression";
  }
}

function describeMinute(minutes: readonly number[]): string {
  if (minutes.length === 60) return "Every minute";
  if (minutes.length === 1) return `At minute ${minutes[0]}`;
  const step = detectStep(minutes, 0, 59);
  if (step && minutes[0] === 0 && step > 1) return `Every ${step} minutes`;
  if (isConsecutive(minutes) && minutes.length > 2) {
    return `At minutes ${minutes[0]}-${minutes[minutes.length - 1]}`;
  }
  return `At minutes ${formatStringList(minutes.map(String))}`;
}

function describeHour(hours: readonly number[]): string {
  if (hours.length === 1) return `at ${formatHour(hours[0]!)}`;
  const step = detectStep(hours, 0, 23);
  if (step && hours[0] === 0 && hours.length >= 4) return `every ${step} hours`;
  if (isConsecutive(hours) && hours.length > 2) {
    return `between ${formatHour(hours[0]!)} and ${formatHour(hours[hours.length - 1]!)}`;
  }
  return `at ${formatStringList(hours.map(formatHour))}`;
}

function describeDay(days: readonly number[], isWildcard: boolean): string {
  if (isWildcard || days.length === 31) return "";
  if (days.length === 1) return `on the ${formatOrdinal(days[0]!)}`;
  const step = detectStep(days, 1, 31);
  if (step && days[0] === 1 && days.length >= 4) return `every ${step} days`;
  if (isConsecutive(days) && days.length > 1) {
    return `on the ${formatOrdinal(days[0]!)} through ${formatOrdinal(days[days.length - 1]!)}`;
  }
  return `on the ${formatStringList(days.map(formatOrdinal))}`;
}

function describeWeekday(weekdays: readonly number[], isWildcard: boolean): string {
  if (isWildcard || weekdays.length === 7) return "";
  if (weekdays.length === 1) return `on ${WEEKDAY_NAMES[weekdays[0]!]}s`;
  if (weekdays.length === 5 && weekdays.join("") === "12345") return "on weekdays";
  if (weekdays.length === 2 && weekdays.includes(0) && weekdays.includes(6)) return "on weekends";
  const wrap = detectWeekdayWrapAround(weekdays);
  if (wrap) return `on ${WEEKDAY_NAMES[wrap.start]} through Sunday`;
  if (isConsecutive(weekdays)) {
    return `on ${WEEKDAY_NAMES[weekdays[0]!]} through ${WEEKDAY_NAMES[weekdays[weekdays.length - 1]!]}`;
  }
  return `on ${formatStringList(weekdays.map((d) => `${WEEKDAY_NAMES[d]}s`))}`;
}

function describeMonth(months: readonly number[]): string {
  if (months.length === 1) return `in ${MONTH_NAMES[months[0]!]}`;
  const step = detectStep(months, 0, 11);
  if (step && months[0] === 0 && months.length >= 3) return `every ${step} months`;
  if (isConsecutive(months) && months.length > 1) {
    return `in ${MONTH_NAMES[months[0]!]}-${MONTH_NAMES[months[months.length - 1]!]}`;
  }
  return `in ${formatStringList(months.map((m) => MONTH_NAMES[m]!))}`;
}

function formatHour(hour: number): string {
  if (hour === 0) return "12 AM";
  if (hour === 12) return "12 PM";
  return hour < 12 ? `${hour} AM` : `${hour - 12} PM`;
}

function formatTime(hour: number, minute: number): string {
  const h = hour === 0 ? 12 : hour > 12 ? hour - 12 : hour;
  const period = hour < 12 ? "AM" : "PM";
  return `${h}:${String(minute).padStart(2, "0")} ${period}`;
}

function formatOrdinal(n: number): string {
  if (n >= 11 && n <= 13) return `${n}th`;
  return `${n}${ORDINAL_SUFFIXES[n % 10] ?? "th"}`;
}

function formatStringList(items: readonly string[]): string {
  if (items.length === 0) return "";
  if (items.length === 1) return items[0]!;
  if (items.length === 2) return `${items[0]} or ${items[1]}`;
  return `${items.slice(0, -1).join(", ")}, or ${items[items.length - 1]}`;
}

function detectStep(values: readonly number[], min: number, max: number): number | null {
  if (values.length < 2) return null;
  const step = values[1]! - values[0]!;
  if (step <= 0) return null;
  for (let i = 0; i < values.length - 1; i++) {
    if (values[i + 1]! - values[i]! !== step) return null;
  }
  if (values[0] === min) {
    const expectedLast = min + Math.floor((max - min) / step) * step;
    if (values[values.length - 1] === expectedLast) return step;
  }
  return null;
}

function isConsecutive(values: readonly number[]): boolean {
  if (values.length < 2) return false;
  for (let i = 0; i < values.length - 1; i++) {
    if (values[i + 1]! - values[i]! !== 1) return false;
  }
  return true;
}

function detectWeekdayWrapAround(weekdays: readonly number[]): { start: number } | null {
  if (weekdays.length < 3 || !weekdays.includes(0)) return null;
  const withoutSun = weekdays.filter((d) => d !== 0);
  if (withoutSun.length === 0) return null;
  const minW = Math.min(...withoutSun);
  if (minW === 1) return null;
  const maxW = Math.max(...withoutSun);
  if (weekdays.length !== maxW - minW + 2) return null;
  for (let i = minW; i <= maxW; i++) {
    if (!withoutSun.includes(i)) return null;
  }
  return { start: minW };
}
