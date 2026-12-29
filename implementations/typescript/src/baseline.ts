import { getDaysInMonth } from "./bitmask.js";
import { CronError } from "./errors.js";
import { parseRaw } from "./parser.js";
import {
  isZeroOffsetTimezone,
  localWallToUtcBaseline,
  tzOffsetMinutesBaseline,
  wallClockMsBaseline,
} from "./timezone.js";
import type { CronOptions, ParseOptions, ParsedCron } from "./types.js";

const DEFAULT_MAX_ITERATIONS = 1000;

function linearIncludes(arr: readonly number[], value: number): boolean {
  for (let i = 0; i < arr.length; i++) {
    if (arr[i] === value) return true;
  }
  return false;
}

function linearSeek(arr: readonly number[], target: number, forward: boolean): number {
  if (forward) {
    for (let i = 0; i < arr.length; i++) {
      if (arr[i]! >= target) return arr[i]!;
    }
  } else {
    for (let i = arr.length - 1; i >= 0; i--) {
      if (arr[i]! <= target) return arr[i]!;
    }
  }
  return -1;
}

function matchesBaseline(parsed: ParsedCron, wallDate: Date): boolean {
  const s = wallDate.getUTCSeconds();
  const m = wallDate.getUTCMinutes();
  const h = wallDate.getUTCHours();
  const d = wallDate.getUTCDate();
  const mo = wallDate.getUTCMonth();
  const w = wallDate.getUTCDay();

  if (parsed.hasSeconds && !parsed.secondIsWildcard && !linearIncludes(parsed.second, s)) return false;
  if (!parsed.minuteIsWildcard && !linearIncludes(parsed.minute, m)) return false;
  if (!parsed.hourIsWildcard && !linearIncludes(parsed.hour, h)) return false;
  if (!parsed.monthIsWildcard && !linearIncludes(parsed.month, mo)) return false;
  if (parsed.dayIsWildcard && parsed.weekdayIsWildcard) return true;
  if (parsed.dayIsWildcard) return linearIncludes(parsed.weekday, w);
  if (parsed.weekdayIsWildcard) return linearIncludes(parsed.day, d);
  return linearIncludes(parsed.day, d) || linearIncludes(parsed.weekday, w);
}

function matchesDayBaseline(parsed: ParsedCron, day: number, weekday: number): boolean {
  if (parsed.dayIsWildcard && parsed.weekdayIsWildcard) return true;
  if (parsed.dayIsWildcard) return linearIncludes(parsed.weekday, weekday);
  if (parsed.weekdayIsWildcard) return linearIncludes(parsed.day, day);
  return linearIncludes(parsed.day, day) || linearIncludes(parsed.weekday, weekday);
}

function findWallBaseline(
  parsed: ParsedCron,
  expression: string,
  startMs: number,
  forward: boolean,
  maxIterations: number,
): number {
  const cur = new Date(startMs);
  cur.setUTCMilliseconds(0);
  if (!parsed.hasSeconds) cur.setUTCSeconds(0);

  const firstH = forward ? parsed.hour[0]! : parsed.hour[parsed.hour.length - 1]!;
  const firstM = forward ? parsed.minute[0]! : parsed.minute[parsed.minute.length - 1]!;
  const firstS = forward ? parsed.second[0]! : parsed.second[parsed.second.length - 1]!;

  // Baseline walks month-by-month and day-by-day using Date objects and linear array scans.
  let monthSteps = 0;
  while (monthSteps < maxIterations) {
    const mo = cur.getUTCMonth();
    if (!parsed.monthIsWildcard && !linearIncludes(parsed.month, mo)) {
      if (forward) {
        cur.setUTCDate(1);
        cur.setUTCMonth(mo + 1);
        cur.setUTCHours(firstH, firstM, parsed.hasSeconds ? firstS : 0, 0);
      } else {
        cur.setUTCDate(0);
        cur.setUTCHours(firstH, firstM, parsed.hasSeconds ? firstS : 0, 0);
      }
      monthSteps++;
      continue;
    }

    const year = cur.getUTCFullYear();
    const dim = getDaysInMonth(year, mo);
    const d = cur.getUTCDate();
    if (!matchesDayBaseline(parsed, d, cur.getUTCDay())) {
      if (forward) {
        if (d < dim) cur.setUTCDate(d + 1);
        else {
          cur.setUTCDate(1);
          cur.setUTCMonth(mo + 1);
          monthSteps++;
        }
      } else {
        if (d > 1) cur.setUTCDate(d - 1);
        else {
          cur.setUTCDate(0);
          monthSteps++;
        }
      }
      cur.setUTCHours(firstH, firstM, parsed.hasSeconds ? firstS : 0, 0);
      continue;
    }

    const h = linearSeek(parsed.hour, cur.getUTCHours(), forward);
    if (h < 0) {
      if (forward) {
        if (d < dim) cur.setUTCDate(d + 1);
        else {
          cur.setUTCDate(1);
          cur.setUTCMonth(mo + 1);
          monthSteps++;
        }
      } else {
        if (d > 1) cur.setUTCDate(d - 1);
        else {
          cur.setUTCDate(0);
          monthSteps++;
        }
      }
      cur.setUTCHours(firstH, firstM, parsed.hasSeconds ? firstS : 0, 0);
      continue;
    }

    if (h !== cur.getUTCHours()) {
      cur.setUTCHours(h, firstM, parsed.hasSeconds ? firstS : 0, 0);
    }

    const m = linearSeek(parsed.minute, cur.getUTCMinutes(), forward);
    if (m < 0) {
      const nextH = linearSeek(parsed.hour, forward ? h + 1 : h - 1, forward);
      if (nextH < 0) {
        if (forward) {
          if (d < dim) cur.setUTCDate(d + 1);
          else {
            cur.setUTCDate(1);
            cur.setUTCMonth(mo + 1);
            monthSteps++;
          }
        } else {
          if (d > 1) cur.setUTCDate(d - 1);
          else {
            cur.setUTCDate(0);
            monthSteps++;
          }
        }
        cur.setUTCHours(firstH, firstM, parsed.hasSeconds ? firstS : 0, 0);
      } else {
        cur.setUTCHours(nextH, firstM, parsed.hasSeconds ? firstS : 0, 0);
      }
      continue;
    }

    if (m !== cur.getUTCMinutes()) {
      cur.setUTCMinutes(m, parsed.hasSeconds ? firstS : 0, 0);
    }

    if (parsed.hasSeconds) {
      const s = linearSeek(parsed.second, cur.getUTCSeconds(), forward);
      if (s < 0) {
        const nextM = linearSeek(parsed.minute, forward ? m + 1 : m - 1, forward);
        if (nextM < 0) {
          const nextH = linearSeek(parsed.hour, forward ? h + 1 : h - 1, forward);
          if (nextH < 0) {
            if (forward) {
              if (d < dim) cur.setUTCDate(d + 1);
              else {
                cur.setUTCDate(1);
                cur.setUTCMonth(mo + 1);
                monthSteps++;
              }
            } else {
              if (d > 1) cur.setUTCDate(d - 1);
              else {
                cur.setUTCDate(0);
                monthSteps++;
              }
            }
            cur.setUTCHours(firstH, firstM, firstS, 0);
          } else {
            cur.setUTCHours(nextH, firstM, firstS, 0);
          }
        } else {
          cur.setUTCMinutes(nextM, firstS, 0);
        }
        continue;
      }
      cur.setUTCSeconds(s, 0);
    }

    if (matchesBaseline(parsed, cur)) return cur.getTime();
    cur.setTime(cur.getTime() + (forward ? 60_000 : -60_000));
  }

  throw new CronError(
    "SEARCH_EXHAUSTED",
    `No match found for "${expression}" within iteration limit`,
    expression,
  );
}

/** Baseline parse (no caching, no bitmasks). */
export function parseBaseline(expression: string, options?: ParseOptions): ParsedCron {
  return parseRaw(expression, options);
}

export function isValidBaseline(expression: string, options?: ParseOptions): boolean {
  try {
    parseRaw(expression, options);
    return true;
  } catch {
    return false;
  }
}

export function isMatchBaseline(expression: string, date: Date, options?: CronOptions): boolean {
  const parsed = parseRaw(expression, options);
  const ms = date.getTime();
  if (Number.isNaN(ms)) {
    throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", expression);
  }
  const tz = options?.timezone;
  const wallMs = tz !== undefined && !isZeroOffsetTimezone(tz) ? wallClockMsBaseline(ms, tz) : ms;
  return matchesBaseline(parsed, new Date(wallMs));
}

export function nextRunBaseline(expression: string, options?: CronOptions): Date {
  const parsed = parseRaw(expression, options);
  const from = options?.from ?? new Date();
  const fromMs = from.getTime();
  if (Number.isNaN(fromMs)) throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", expression);
  const tz = options?.timezone;
  const useTz = tz !== undefined && !isZeroOffsetTimezone(tz);
  const stepMs = parsed.hasSeconds ? 1000 : 60_000;
  const maxIter = options?.maxIterations ?? DEFAULT_MAX_ITERATIONS;

  const baseMs = useTz ? wallClockMsBaseline(fromMs, tz) : fromMs;
  const startMs = Math.floor(baseMs / stepMs) * stepMs + stepMs;
  const matchWall = findWallBaseline(parsed, expression, startMs, true, maxIter);
  if (!useTz) return new Date(matchWall);

  const utcMs = localWallToUtcBaseline(matchWall, tz);
  if (utcMs <= fromMs) {
    const shiftMin = tzOffsetMinutesBaseline(utcMs, tz) - tzOffsetMinutesBaseline(utcMs + 86_400_000, tz);
    if (shiftMin > 0) {
      const candidate = utcMs + shiftMin * 60_000;
      if (candidate > fromMs && matchesBaseline(parsed, new Date(wallClockMsBaseline(candidate, tz)))) {
        return new Date(candidate);
      }
    }
    return nextRunBaseline(expression, { ...options, from: new Date(fromMs + stepMs) });
  }
  return new Date(utcMs);
}

export function previousRunBaseline(expression: string, options?: CronOptions): Date {
  const parsed = parseRaw(expression, options);
  const from = options?.from ?? new Date();
  const fromMs = from.getTime();
  if (Number.isNaN(fromMs)) throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", expression);
  const tz = options?.timezone;
  const useTz = tz !== undefined && !isZeroOffsetTimezone(tz);
  const stepMs = parsed.hasSeconds ? 1000 : 60_000;
  const maxIter = options?.maxIterations ?? DEFAULT_MAX_ITERATIONS;

  const baseMs = useTz ? wallClockMsBaseline(fromMs, tz) : fromMs;
  const startMs = fromMs % stepMs === 0 ? baseMs - stepMs : Math.floor(baseMs / stepMs) * stepMs;
  const matchWall = findWallBaseline(parsed, expression, startMs, false, maxIter);
  if (!useTz) return new Date(matchWall);

  const utcMs = localWallToUtcBaseline(matchWall, tz);
  if (utcMs >= fromMs) {
    const earlier = findWallBaseline(parsed, expression, matchWall - stepMs, false, maxIter);
    return new Date(localWallToUtcBaseline(earlier, tz));
  }
  return new Date(utcMs);
}

export function nextRunsBaseline(expression: string, count: number, options?: CronOptions): Date[] {
  if (count <= 0) return [];
  const out: Date[] = [];
  let cur = options?.from ?? new Date();
  for (let i = 0; i < count; i++) {
    const n = nextRunBaseline(expression, { ...options, from: cur });
    out.push(n);
    cur = n;
  }
  return out;
}

export function previousRunsBaseline(expression: string, count: number, options?: CronOptions): Date[] {
  if (count <= 0) return [];
  const out: Date[] = [];
  let cur = options?.from ?? new Date();
  for (let i = 0; i < count; i++) {
    const p = previousRunBaseline(expression, { ...options, from: cur });
    out.push(p);
    cur = p;
  }
  return out;
}
