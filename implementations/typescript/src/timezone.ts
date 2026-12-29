import { CronError } from "./errors.js";

const ZERO_OFFSET_ZONES = new Set(["UTC", "Etc/UTC", "GMT", "Etc/GMT"]);

const FORMATTER_CACHE = new Map<string, Intl.DateTimeFormat>();
const VALIDATED_ZONES = new Set<string>(ZERO_OFFSET_ZONES);
const MAX_FORMATTER_CACHE = 256;

export function isZeroOffsetTimezone(tz: string): boolean {
  return ZERO_OFFSET_ZONES.has(tz);
}

export function getCachedFormatter(tz: string): Intl.DateTimeFormat {
  let fmt = FORMATTER_CACHE.get(tz);
  if (fmt !== undefined) return fmt;

  if (tz.trim().length === 0) {
    throw new CronError("INVALID_TIMEZONE", `Invalid timezone: "${tz}"`);
  }

  try {
    fmt = new Intl.DateTimeFormat("en-US", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    });
  } catch {
    throw new CronError("INVALID_TIMEZONE", `Invalid timezone: "${tz}"`);
  }

  if (FORMATTER_CACHE.size >= MAX_FORMATTER_CACHE) {
    const oldest = FORMATTER_CACHE.keys().next().value;
    if (oldest !== undefined) FORMATTER_CACHE.delete(oldest);
  }
  FORMATTER_CACHE.set(tz, fmt);
  VALIDATED_ZONES.add(tz);
  return fmt;
}

export function validateTimezone(tz: string): void {
  if (VALIDATED_ZONES.has(tz)) return;
  if (tz.trim().length === 0) {
    throw new CronError("INVALID_TIMEZONE", `Invalid timezone: "${tz}"`);
  }
  getCachedFormatter(tz);
}

export function clearTimezoneCache(): void {
  FORMATTER_CACHE.clear();
  VALIDATED_ZONES.clear();
  for (const z of ZERO_OFFSET_ZONES) VALIDATED_ZONES.add(z);
}

/**
 * Optimized wall-clock extraction using cached Intl.DateTimeFormat.formatToParts.
 * Returns epoch milliseconds representing the local wall-clock instant as if it were UTC.
 */
export function wallClockMsCached(utcMs: number, tz: string): number {
  if (ZERO_OFFSET_ZONES.has(tz)) return utcMs;
  const fmt = getCachedFormatter(tz);
  const parts = fmt.formatToParts(new Date(utcMs));
  let year = 0;
  let month = 0;
  let day = 0;
  let hour = 0;
  let minute = 0;
  let second = 0;
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i]!;
    switch (p.type) {
      case "year":
        year = Number(p.value);
        break;
      case "month":
        month = Number(p.value);
        break;
      case "day":
        day = Number(p.value);
        break;
      case "hour":
        hour = Number(p.value) % 24;
        break;
      case "minute":
        minute = Number(p.value);
        break;
      case "second":
        second = Number(p.value);
        break;
    }
  }
  return Date.UTC(year, month - 1, day, hour, minute, second);
}

/**
 * Baseline wall-clock extraction (intentionally uncached, mimicking cron-fast).
 */
export function wallClockMsBaseline(utcMs: number, tz: string): number {
  if (ZERO_OFFSET_ZONES.has(tz)) return utcMs;
  if (tz.trim().length === 0) {
    throw new CronError("INVALID_TIMEZONE", `Invalid timezone: "${tz}"`);
  }
  let str: string;
  try {
    str = new Date(utcMs).toLocaleString("en-US", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
  } catch {
    throw new CronError("INVALID_TIMEZONE", `Invalid timezone: "${tz}"`);
  }
  const [datePart = "", timePart = ""] = str.split(", ");
  const [month = 1, day = 1, year = 1970] = datePart.split("/").map(Number);
  const [hour = 0, minute = 0, second = 0] = timePart.split(":").map(Number);
  return Date.UTC(year, month - 1, day, hour % 24, minute, second);
}

function localWallToUtcImpl(
  targetWallMs: number,
  tz: string,
  wallFn: (utcMs: number, zone: string) => number,
): number {
  if (ZERO_OFFSET_ZONES.has(tz)) return targetWallMs;

  // Start 3 hours before target wall time so iterative refinement always
  // converges forward onto the FIRST pass of any DST fall-back overlap.
  let guess = targetWallMs - 10_800_000;
  let bestGuess = guess;
  let bestDiff = Infinity;

  for (let i = 0; i < 4; i++) {
    const got = wallFn(guess, tz);
    const diff = Math.abs(targetWallMs - got);
    if (diff < bestDiff || (diff === bestDiff && guess > bestGuess)) {
      bestDiff = diff;
      bestGuess = guess;
    }
    if (got === targetWallMs) return guess;
    guess += targetWallMs - got;
  }

  // Target wall time is likely inside a DST spring-forward gap.
  // Advance by 1 hour and converge onto the post-gap instant.
  const oneHourLater = targetWallMs + 3_600_000;
  let guessLater = oneHourLater - 10_800_000;
  for (let i = 0; i < 4; i++) {
    const got = wallFn(guessLater, tz);
    if (got === oneHourLater) return guessLater;
    guessLater += oneHourLater - got;
  }

  // Fallback: probe forward for transitions with non-1h gaps (e.g., 30-min Lord Howe)
  const thirtyMinLater = targetWallMs + 1_800_000;
  let guessHalf = thirtyMinLater - 10_800_000;
  for (let i = 0; i < 4; i++) {
    const got = wallFn(guessHalf, tz);
    if (got === thirtyMinLater) return guessHalf;
    guessHalf += thirtyMinLater - got;
  }

  return bestGuess;
}

export function localWallToUtcCached(targetWallMs: number, tz: string): number {
  return localWallToUtcImpl(targetWallMs, tz, wallClockMsCached);
}

export function localWallToUtcBaseline(targetWallMs: number, tz: string): number {
  return localWallToUtcImpl(targetWallMs, tz, wallClockMsBaseline);
}

export function tzOffsetMinutesCached(utcMs: number, tz: string): number {
  if (ZERO_OFFSET_ZONES.has(tz)) return 0;
  return (wallClockMsCached(utcMs, tz) - utcMs) / 60_000;
}

export function tzOffsetMinutesBaseline(utcMs: number, tz: string): number {
  if (ZERO_OFFSET_ZONES.has(tz)) return 0;
  return (wallClockMsBaseline(utcMs, tz) - utcMs) / 60_000;
}
