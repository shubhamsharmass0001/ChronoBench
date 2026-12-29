import {
  buildMask32,
  buildMask60,
  civilFromDays,
  ctz32,
  firstBit32,
  firstBit60,
  getDaysInMonth,
  hasBit32,
  hasBit60,
  lastBit32,
  lastBit60,
  nextBit32,
  nextBit60,
  prevBit32,
  prevBit60,
  weekdayFromDays,
} from "./bitmask.js";
import { describeParsed } from "./describe.js";
import { CronError } from "./errors.js";
import {
  isZeroOffsetTimezone,
  localWallToUtcCached,
  tzOffsetMinutesCached,
  validateTimezone,
  wallClockMsCached,
} from "./timezone.js";
import type { CronOptions, Mask60, ParsedCron } from "./types.js";

const DEFAULT_MAX_ITERATIONS = 1000;
const DAY_MS = 86_400_000;

/**
 * Immutable compiled cron representation with precomputed bitmasks for O(1) matching
 * and hardware bit-scan jumping (clz32/ctz32).
 */
export class CompiledCron {
  readonly expression: string;
  readonly parsed: ParsedCron;
  readonly hasSeconds: boolean;

  readonly secondMask: Mask60;
  readonly minuteMask: Mask60;
  readonly hourMask: number;
  readonly dayMask: number;
  readonly monthMask: number;
  readonly weekdayMask: number;

  readonly firstSecond: number;
  readonly lastSecond: number;
  readonly firstMinute: number;
  readonly lastMinute: number;
  readonly firstHour: number;
  readonly lastHour: number;

  readonly allDays: boolean;
  readonly secondIsWildcard: boolean;
  readonly minuteIsWildcard: boolean;
  readonly hourIsWildcard: boolean;
  readonly dayIsWildcard: boolean;
  readonly monthIsWildcard: boolean;
  readonly weekdayIsWildcard: boolean;

  constructor(expression: string, parsed: ParsedCron) {
    this.expression = expression;
    this.parsed = parsed;
    this.hasSeconds = parsed.hasSeconds;

    this.secondMask = buildMask60(parsed.second);
    this.minuteMask = buildMask60(parsed.minute);
    this.hourMask = buildMask32(parsed.hour);
    this.dayMask = buildMask32(parsed.day);
    this.monthMask = buildMask32(parsed.month);
    this.weekdayMask = buildMask32(parsed.weekday);

    this.firstSecond = firstBit60(this.secondMask);
    this.lastSecond = lastBit60(this.secondMask);
    this.firstMinute = firstBit60(this.minuteMask);
    this.lastMinute = lastBit60(this.minuteMask);
    this.firstHour = firstBit32(this.hourMask);
    this.lastHour = lastBit32(this.hourMask);

    this.secondIsWildcard = parsed.secondIsWildcard;
    this.minuteIsWildcard = parsed.minuteIsWildcard;
    this.hourIsWildcard = parsed.hourIsWildcard;
    this.dayIsWildcard = parsed.dayIsWildcard;
    this.monthIsWildcard = parsed.monthIsWildcard;
    this.weekdayIsWildcard = parsed.weekdayIsWildcard;
    this.allDays = this.dayIsWildcard && this.monthIsWildcard && this.weekdayIsWildcard;
  }

  /** O(1) bitmask match against a wall-clock epoch millisecond timestamp. */
  matchesWallMs(wallMs: number): boolean {
    const days = Math.floor(wallMs / DAY_MS);
    const todMs = wallMs - days * DAY_MS;
    const todSec = Math.floor(todMs / 1000);
    const s = todSec % 60;
    const totMin = (todSec - s) / 60;
    const m = totMin % 60;
    const h = (totMin - m) / 60;

    if (this.hasSeconds && !this.secondIsWildcard && !hasBit60(this.secondMask, s)) return false;
    if (!this.minuteIsWildcard && !hasBit60(this.minuteMask, m)) return false;
    if (!this.hourIsWildcard && !hasBit32(this.hourMask, h)) return false;

    if (this.allDays) return true;
    const { month, day } = civilFromDays(days);
    if (!this.monthIsWildcard && !hasBit32(this.monthMask, month)) return false;
    if (this.dayIsWildcard && this.weekdayIsWildcard) return true;
    if (this.dayIsWildcard) return hasBit32(this.weekdayMask, weekdayFromDays(days));
    if (this.weekdayIsWildcard) return hasBit32(this.dayMask, day);
    return hasBit32(this.dayMask, day) || hasBit32(this.weekdayMask, weekdayFromDays(days));
  }

  isMatch(date: Date, options?: Pick<CronOptions, "timezone">): boolean {
    const ms = date.getTime();
    if (Number.isNaN(ms)) {
      throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", this.expression);
    }
    const tz = options?.timezone;
    if (tz !== undefined) {
      validateTimezone(tz);
      const wallMs = isZeroOffsetTimezone(tz) ? ms : wallClockMsCached(ms, tz);
      return this.matchesWallMs(wallMs);
    }
    return this.matchesWallMs(ms);
  }

  private findDay(startDays: number, forward: boolean, maxIterations: number): number {
    let days = startDays;
    let { year, month, day } = civilFromDays(days);

    const monthMask = this.monthMask;
    const dayMask = this.dayIsWildcard ? 0 : this.dayMask;
    const weekdayMask = this.weekdayIsWildcard ? 0 : this.weekdayMask;
    const anyDay = dayMask === 0 && weekdayMask === 0 ? -1 : 0;

    for (let i = 0; i < maxIterations; i++) {
      const dim = getDaysInMonth(year, month);
      if (day === 0) day = dim;
      if ((monthMask >>> month) & 1) {
        let bits = dayMask | anyDay;
        if (weekdayMask !== 0) {
          // Weekday of day 1 of this month (1970-01-01 = Thu = 4 -> (days - day + 1 + 4) % 7)
          const w1 = (((days - day + 5) % 7) + 7) % 7;
          let p = (((weekdayMask | (weekdayMask << 7)) >>> w1) & 127) << 1;
          p |= p << 7;
          bits |= p | (p << 14) | (p << 28);
        }
        bits = forward ? bits & (-1 << day) : bits & (-1 >>> (31 - day)) & -2;
        if (bits !== 0) {
          const d = forward ? ctz32(bits) : 31 - Math.clz32(bits);
          if (d <= dim) return days + d - day;
        }
      }
      if (forward) {
        days += dim - day + 1;
        day = 1;
        if (++month > 11) {
          month = 0;
          year++;
        }
      } else {
        days -= day;
        day = 0;
        if (--month < 0) {
          month = 11;
          year--;
        }
      }
    }

    throw new CronError(
      "SEARCH_EXHAUSTED",
      `No match found for "${this.expression}" within iteration limit`,
      this.expression,
    );
  }

  private findWallMs(startWallMs: number, forward: boolean, maxIterations: number): number {
    const firstH = forward ? this.firstHour : this.lastHour;
    const firstM = forward ? this.firstMinute : this.lastMinute;
    const firstS = forward ? this.firstSecond : this.lastSecond;

    let days = Math.floor(startWallMs / DAY_MS);
    const todSec = Math.floor((startWallMs - days * DAY_MS) / 1000);
    const s0 = todSec % 60;
    const totMin = (todSec - s0) / 60;
    const m0 = totMin % 60;
    const h0 = (totMin - m0) / 60;

    let h = this.hourIsWildcard ? h0 : forward ? nextBit32(this.hourMask, h0) : prevBit32(this.hourMask, h0);
    let m = firstM;
    let s = this.hasSeconds ? firstS : 0;

    if (h === h0) {
      m = this.minuteIsWildcard
        ? m0
        : forward
          ? nextBit60(this.minuteMask, m0)
          : prevBit60(this.minuteMask, m0);
      if (m === m0 && this.hasSeconds) {
        s = this.secondIsWildcard
          ? s0
          : forward
            ? nextBit60(this.secondMask, s0)
            : prevBit60(this.secondMask, s0);
        if (s < 0) {
          s = firstS;
          m = forward ? nextBit60(this.minuteMask, m0 + 1) : prevBit60(this.minuteMask, m0 - 1);
        }
      } else if (m !== m0 && this.hasSeconds) {
        s = firstS;
      }

      if (m < 0) {
        m = firstM;
        s = this.hasSeconds ? firstS : 0;
        h = forward ? nextBit32(this.hourMask, h0 + 1) : prevBit32(this.hourMask, h0 - 1);
      }
    }

    if (h < 0) {
      h = firstH;
      m = firstM;
      s = this.hasSeconds ? firstS : 0;
      days += forward ? 1 : -1;
    }

    if (!this.allDays) {
      const foundDays = this.findDay(days, forward, maxIterations);
      if (foundDays !== days) {
        days = foundDays;
        h = firstH;
        m = firstM;
        s = this.hasSeconds ? firstS : 0;
      }
    }

    return days * DAY_MS + h * 3_600_000 + m * 60_000 + (this.hasSeconds ? s * 1000 : 0);
  }

  private nextFromMs(fromMs: number, tz: string | undefined, maxIterations: number): number {
    const useTz = tz !== undefined && !isZeroOffsetTimezone(tz);
    const stepMs = this.hasSeconds ? 1000 : 60_000;
    const baseMs = useTz ? wallClockMsCached(fromMs, tz) : fromMs;
    const startWallMs = Math.floor(baseMs / stepMs) * stepMs + stepMs;

    const matchWallMs = this.findWallMs(startWallMs, true, maxIterations);
    if (!useTz) return matchWallMs;

    const resultUtcMs = localWallToUtcCached(matchWallMs, tz);
    // DST fall-back re-resolve: if first pass <= from, shift to second pass.
    if (resultUtcMs <= fromMs) {
      const shiftMin =
        tzOffsetMinutesCached(resultUtcMs, tz) - tzOffsetMinutesCached(resultUtcMs + DAY_MS, tz);
      if (shiftMin > 0) {
        const secondPass = resultUtcMs + shiftMin * 60_000;
        if (secondPass > fromMs && this.matchesWallMs(wallClockMsCached(secondPass, tz))) {
          return secondPass;
        }
      }
      // Fallback: step past the ambiguous instant and search forward cleanly.
      return this.nextFromMs(fromMs + stepMs, tz, maxIterations);
    }
    return resultUtcMs;
  }

  private prevFromMs(fromMs: number, tz: string | undefined, maxIterations: number): number {
    const useTz = tz !== undefined && !isZeroOffsetTimezone(tz);
    const stepMs = this.hasSeconds ? 1000 : 60_000;
    const baseMs = useTz ? wallClockMsCached(fromMs, tz) : fromMs;
    const startWallMs = fromMs % stepMs === 0 ? baseMs - stepMs : Math.floor(baseMs / stepMs) * stepMs;

    const matchWallMs = this.findWallMs(startWallMs, false, maxIterations);
    if (!useTz) return matchWallMs;

    const resultUtcMs = localWallToUtcCached(matchWallMs, tz);
    if (resultUtcMs >= fromMs) {
      // Edge case around DST gap/transition: step back and resolve earlier match.
      const prevWallMs = this.findWallMs(matchWallMs - stepMs, false, maxIterations);
      return localWallToUtcCached(prevWallMs, tz);
    }
    return resultUtcMs;
  }

  nextRun(options?: CronOptions): Date {
    const from = options?.from ?? new Date();
    const fromMs = from.getTime();
    if (Number.isNaN(fromMs)) {
      throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", this.expression);
    }
    const tz = options?.timezone;
    if (tz !== undefined) validateTimezone(tz);
    const maxIter = options?.maxIterations ?? DEFAULT_MAX_ITERATIONS;
    return new Date(this.nextFromMs(fromMs, tz, maxIter));
  }

  previousRun(options?: CronOptions): Date {
    const from = options?.from ?? new Date();
    const fromMs = from.getTime();
    if (Number.isNaN(fromMs)) {
      throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", this.expression);
    }
    const tz = options?.timezone;
    if (tz !== undefined) validateTimezone(tz);
    const maxIter = options?.maxIterations ?? DEFAULT_MAX_ITERATIONS;
    return new Date(this.prevFromMs(fromMs, tz, maxIter));
  }

  nextRuns(count: number, options?: CronOptions): Date[] {
    if (count <= 0) return [];
    const from = options?.from ?? new Date();
    const fromMs = from.getTime();
    if (Number.isNaN(fromMs)) {
      throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", this.expression);
    }
    const tz = options?.timezone;
    if (tz !== undefined) validateTimezone(tz);
    const maxIter = options?.maxIterations ?? DEFAULT_MAX_ITERATIONS;
    const useTz = tz !== undefined && !isZeroOffsetTimezone(tz);
    const stepMs = this.hasSeconds ? 1000 : 60_000;

    const results: Date[] = new Array(count);
    if (!useTz) {
      let cursor = Math.floor(fromMs / stepMs) * stepMs + stepMs;
      for (let i = 0; i < count; i++) {
        const match = this.findWallMs(cursor, true, maxIter);
        results[i] = new Date(match);
        cursor = match + stepMs;
      }
      return results;
    }

    let current = fromMs;
    for (let i = 0; i < count; i++) {
      const nextMs = this.nextFromMs(current, tz, maxIter);
      results[i] = new Date(nextMs);
      current = nextMs;
    }
    return results;
  }

  previousRuns(count: number, options?: CronOptions): Date[] {
    if (count <= 0) return [];
    const from = options?.from ?? new Date();
    const fromMs = from.getTime();
    if (Number.isNaN(fromMs)) {
      throw new CronError("INVALID_TIMESTAMP", "Invalid Date timestamp", this.expression);
    }
    const tz = options?.timezone;
    if (tz !== undefined) validateTimezone(tz);
    const maxIter = options?.maxIterations ?? DEFAULT_MAX_ITERATIONS;
    const useTz = tz !== undefined && !isZeroOffsetTimezone(tz);
    const stepMs = this.hasSeconds ? 1000 : 60_000;

    const results: Date[] = new Array(count);
    if (!useTz) {
      let cursor = fromMs % stepMs === 0 ? fromMs - stepMs : Math.floor(fromMs / stepMs) * stepMs;
      for (let i = 0; i < count; i++) {
        const match = this.findWallMs(cursor, false, maxIter);
        results[i] = new Date(match);
        cursor = match - stepMs;
      }
      return results;
    }

    let current = fromMs;
    for (let i = 0; i < count; i++) {
      const prevMs = this.prevFromMs(current, tz, maxIter);
      results[i] = new Date(prevMs);
      current = prevMs;
    }
    return results;
  }

  describe(): string {
    return describeParsed(this.parsed);
  }
}
