import type { Mask60 } from "./types.js";

const DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] as const;

export function isLeapYear(year: number): boolean {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

/**
 * Days in month for proleptic Gregorian year and 0-indexed month (0=Jan, 11=Dec).
 */
export function getDaysInMonth(year: number, month: number): number {
  if (month === 1 && isLeapYear(year)) return 29;
  return DAYS_IN_MONTH[month]!;
}

/**
 * Howard Hinnant's days_from_civil (proleptic Gregorian, 1970-01-01 = 0).
 * month is 0-indexed (0=Jan..11=Dec), day is 1-indexed (1..31).
 */
export function daysFromCivil(year: number, month0: number, day: number): number {
  const m = month0 + 1;
  const y = m <= 2 ? year - 1 : year;
  const era = Math.floor(y / 400);
  const yoe = y - era * 400; // [0, 399]
  const mp = m > 2 ? m - 3 : m + 9; // [0, 11]
  const doy = Math.floor((153 * mp + 2) / 5) + day - 1; // [0, 365]
  const doe = yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy; // [0, 146096]
  return era * 146097 + doe - 719468;
}

/**
 * Howard Hinnant's civil_from_days (returns 0-indexed month 0..11, 1-indexed day 1..31).
 */
export function civilFromDays(days: number): { year: number; month: number; day: number } {
  const z = days + 719468;
  const era = Math.floor(z / 146097);
  const doe = z - era * 146097;
  const yoe = Math.floor((doe - Math.floor(doe / 1460) + Math.floor(doe / 36524) - Math.floor(doe / 146096)) / 365);
  const y = yoe + era * 400;
  const doy = doe - (365 * yoe + Math.floor(yoe / 4) - Math.floor(yoe / 100));
  const mp = Math.floor((5 * doy + 2) / 153);
  const day = doy - Math.floor((153 * mp + 2) / 5) + 1;
  const month = mp < 10 ? mp + 2 : mp - 10;
  const year = y + (month < 2 ? 1 : 0);
  return { year, month, day };
}

/** Weekday 0=Sun..6=Sat for epoch day (1970-01-01 was Thursday = 4). */
export function weekdayFromDays(days: number): number {
  return (((days + 4) % 7) + 7) % 7;
}

export function buildMask32(values: readonly number[]): number {
  let mask = 0;
  for (let i = 0; i < values.length; i++) {
    mask |= 1 << values[i]!;
  }
  return mask;
}

export function buildMask60(values: readonly number[]): Mask60 {
  let lo = 0;
  let hi = 0;
  for (let i = 0; i < values.length; i++) {
    const v = values[i]!;
    if (v < 32) lo |= 1 << v;
    else hi |= 1 << (v - 32);
  }
  return { lo: lo >>> 0, hi: hi >>> 0 };
}

export function hasBit32(mask: number, bit: number): boolean {
  return ((mask >>> bit) & 1) !== 0;
}

export function hasBit60(mask: Mask60, bit: number): boolean {
  if (bit < 32) return ((mask.lo >>> bit) & 1) !== 0;
  return ((mask.hi >>> (bit - 32)) & 1) !== 0;
}

/** Count trailing zeros of a non-zero 32-bit integer. */
export function ctz32(x: number): number {
  return 31 - Math.clz32(x & -x);
}

/** First set bit >= target in a 32-bit mask, or -1 if none. */
export function nextBit32(mask: number, target: number): number {
  if (target < 0) target = 0;
  if (target >= 32) return -1;
  const shifted = mask & ((-1 << target) | 0);
  return shifted === 0 ? -1 : ctz32(shifted);
}

/** Last set bit <= target in a 32-bit mask, or -1 if none. */
export function prevBit32(mask: number, target: number): number {
  if (target < 0) return -1;
  if (target > 31) target = 31;
  const masked = mask & (-1 >>> (31 - target));
  return masked === 0 ? -1 : 31 - Math.clz32(masked);
}

/** First set bit >= target in a 60-bit mask, or -1 if none. */
export function nextBit60(mask: Mask60, target: number): number {
  if (target < 0) target = 0;
  if (target > 59) return -1;
  if (target < 32) {
    const loMasked = (mask.lo & ((-1 << target) | 0)) >>> 0;
    if (loMasked !== 0) return ctz32(loMasked);
    if (mask.hi !== 0) return 32 + ctz32(mask.hi);
    return -1;
  }
  const hiMasked = (mask.hi & ((-1 << (target - 32)) | 0)) >>> 0;
  return hiMasked !== 0 ? 32 + ctz32(hiMasked) : -1;
}

/** Last set bit <= target in a 60-bit mask, or -1 if none. */
export function prevBit60(mask: Mask60, target: number): number {
  if (target < 0) return -1;
  if (target > 59) target = 59;
  if (target >= 32) {
    const hiMasked = (mask.hi & (-1 >>> (63 - target))) >>> 0;
    if (hiMasked !== 0) return 32 + (31 - Math.clz32(hiMasked));
    if (mask.lo !== 0) return 31 - Math.clz32(mask.lo);
    return -1;
  }
  const loMasked = (mask.lo & (-1 >>> (31 - target))) >>> 0;
  return loMasked !== 0 ? 31 - Math.clz32(loMasked) : -1;
}

export function firstBit60(mask: Mask60): number {
  return mask.lo !== 0 ? ctz32(mask.lo) : 32 + ctz32(mask.hi);
}

export function lastBit60(mask: Mask60): number {
  return mask.hi !== 0 ? 32 + (31 - Math.clz32(mask.hi)) : 31 - Math.clz32(mask.lo);
}

export function firstBit32(mask: number): number {
  return ctz32(mask);
}

export function lastBit32(mask: number): number {
  return 31 - Math.clz32(mask);
}

export function maskToSortedArray(mask: Mask60, loBound = 0, hiBound = 59): number[] {
  const out: number[] = [];
  for (let i = loBound; i <= hiBound; i++) {
    if (hasBit60(mask, i)) out.push(i);
  }
  return out;
}

export function mask32ToSortedArray(mask: number, loBound: number, hiBound: number): number[] {
  const out: number[] = [];
  for (let i = loBound; i <= hiBound; i++) {
    if (hasBit32(mask, i)) out.push(i);
  }
  return out;
}
