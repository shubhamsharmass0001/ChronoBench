import { CronError, type CronErrorCode } from "./errors.js";
import type { ParseOptions, ParsedCron } from "./types.js";

const MONTH_NAMES: Readonly<Record<string, number>> = {
  jan: 1,
  feb: 2,
  mar: 3,
  apr: 4,
  may: 5,
  jun: 6,
  jul: 7,
  aug: 8,
  sep: 9,
  oct: 10,
  nov: 11,
  dec: 12,
};

const WEEKDAY_NAMES: Readonly<Record<string, number>> = {
  sun: 0,
  mon: 1,
  tue: 2,
  wed: 3,
  thu: 4,
  fri: 5,
  sat: 6,
};

const ALIASES: Readonly<Record<string, { expr: string; requiresSeconds?: boolean }>> = {
  "@yearly": { expr: "0 0 1 1 *" },
  "@annually": { expr: "0 0 1 1 *" },
  "@monthly": { expr: "0 0 1 * *" },
  "@weekly": { expr: "0 0 * * 0" },
  "@daily": { expr: "0 0 * * *" },
  "@midnight": { expr: "0 0 * * *" },
  "@hourly": { expr: "0 * * * *" },
  "@every_minute": { expr: "* * * * *" },
  "@every_second": { expr: "* * * * * *", requiresSeconds: true },
};

const MAX_DAYS_PER_MONTH = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] as const;

const WC_SECOND = Object.freeze(rangeArray(0, 59));
const WC_MINUTE = WC_SECOND;
const WC_HOUR = Object.freeze(rangeArray(0, 23));
const WC_DAY = Object.freeze(rangeArray(1, 31));
const WC_MONTH = Object.freeze(rangeArray(0, 11));
const WC_WEEKDAY = Object.freeze(rangeArray(0, 6));
const SINGLE_ZERO = Object.freeze([0]);

const SINGLETONS: readonly (readonly number[])[] = Array.from({ length: 60 }, (_, i) =>
  Object.freeze([i]),
);

function rangeArray(lo: number, hi: number): number[] {
  const out: number[] = [];
  for (let i = lo; i <= hi; i++) out.push(i);
  return out;
}

function isAsciiWhitespace(code: number): boolean {
  return code === 32 || (code >= 9 && code <= 13);
}

function isNameChar(code: number): boolean {
  return (code >= 65 && code <= 90) || (code >= 97 && code <= 122);
}

function parseSafeUint(s: string, start: number, hi: number): { value: number; next: number } | null {
  let val = 0;
  let i = start;
  const MAX_SAFE_STEP = 1_000_000_000;
  while (i < hi) {
    const d = s.charCodeAt(i) - 48;
    if (d < 0 || d > 9) break;
    if (val > MAX_SAFE_STEP) {
      // Consume remaining digits so caller rejects as out-of-range without overflow.
      while (i < hi) {
        const d2 = s.charCodeAt(i) - 48;
        if (d2 < 0 || d2 > 9) break;
        i++;
      }
      return { value: Number.MAX_SAFE_INTEGER, next: i };
    }
    val = val * 10 + d;
    i++;
  }
  return i === start ? null : { value: val, next: i };
}

function parseFieldAt(
  s: string,
  lo: number,
  hi: number,
  min: number,
  max: number,
  names?: Readonly<Record<string, number>>,
): number[] | null {
  const values: number[] = [];
  let prev = -1;
  let needsSort = false;
  let i = lo;

  while (i < hi) {
    let isStar = false;
    let isRange = false;
    let start = -1;
    let end = -1;

    if (s.charCodeAt(i) === 42) {
      isStar = true;
      start = min;
      end = max;
      i++;
    } else {
      const startPos = i;
      const c1 = s.charCodeAt(i);
      if (c1 >= 48 && c1 <= 57) {
        const num = parseSafeUint(s, i, hi);
        if (!num) return null;
        start = num.value;
        i = num.next;
      } else if (isNameChar(c1)) {
        const nameStart = i;
        while (i < hi && isNameChar(s.charCodeAt(i))) i++;
        const mapped = names?.[s.slice(nameStart, i).toLowerCase()];
        start = mapped !== undefined ? mapped : -1;
      } else {
        return null;
      }
      if (start < 0) return null;

      if (i < hi && s.charCodeAt(i) === 45) {
        isRange = true;
        i++;
        if (i >= hi) return null;
        const endPos = i;
        const c2 = s.charCodeAt(i);
        if (c2 >= 48 && c2 <= 57) {
          const num = parseSafeUint(s, i, hi);
          if (!num) return null;
          end = num.value;
          i = num.next;
        } else if (isNameChar(c2)) {
          const nameStart = i;
          while (i < hi && isNameChar(s.charCodeAt(i))) i++;
          const mapped = names?.[s.slice(nameStart, i).toLowerCase()];
          end = mapped !== undefined ? mapped : -1;
        } else {
          return null;
        }
        if (end < 0) return null;

        // Weekday SUN promotion matching cron-fast v3.18.0.
        if (max === 7) {
          if (end === 0 && isNameChar(s.charCodeAt(endPos))) end = 7;
          if (start === 0 && isNameChar(s.charCodeAt(startPos))) start = end === 7 ? 7 : 0;
        }
        if (start > end || start < min || end > max) return null;
      } else {
        end = start;
        if (start < min || start > max) return null;
      }
    }

    let step = 1;
    let hasStep = false;
    if (i < hi && s.charCodeAt(i) === 47) {
      hasStep = true;
      i++;
      if (i >= hi) return null;
      const c3 = s.charCodeAt(i);
      if (c3 >= 48 && c3 <= 57) {
        const num = parseSafeUint(s, i, hi);
        if (!num) return null;
        step = num.value;
        i = num.next;
      } else if (isNameChar(c3)) {
        const nameStart = i;
        while (i < hi && isNameChar(s.charCodeAt(i))) i++;
        const mapped = names?.[s.slice(nameStart, i).toLowerCase()];
        step = mapped !== undefined ? mapped : -1;
      } else {
        return null;
      }
      if (step <= 0) return null;
      if (!isStar && !isRange) end = max;
    }

    if (hasStep || isStar || isRange) {
      for (let v = start; v <= end; v += step) {
        if (v <= prev) needsSort = true;
        prev = v;
        values.push(v);
      }
    } else {
      if (start <= prev) needsSort = true;
      prev = start;
      values.push(start);
    }

    if (i < hi) {
      if (s.charCodeAt(i) === 44) {
        i++;
        if (i >= hi) return null; // trailing comma
      } else {
        return null;
      }
    }
  }

  if (values.length === 0) return null;
  if (!needsSort) return values;
  values.sort((a, b) => a - b);
  const deduped: number[] = [values[0]!];
  for (let k = 1; k < values.length; k++) {
    if (values[k] !== values[k - 1]) deduped.push(values[k]!);
  }
  return deduped;
}

function normalizeWeekday(raw: readonly number[]): number[] {
  let hasSeven = false;
  let hasZero = false;
  for (let i = 0; i < raw.length; i++) {
    const v = raw[i]!;
    if (v === 7) hasSeven = true;
    else if (v === 0) hasZero = true;
  }
  if (!hasSeven) return raw as number[];
  const out: number[] = [];
  if (!hasZero) out.push(0);
  for (let i = 0; i < raw.length; i++) {
    const v = raw[i]!;
    if (v !== 7) out.push(v);
  }
  return out;
}

function hasValidDayMonthCombinations(
  days: readonly number[],
  months: readonly number[],
  dayIsWildcard: boolean,
  weekdayIsWildcard: boolean,
): boolean {
  if (dayIsWildcard || months.length === 12 || !weekdayIsWildcard) return true;
  for (let i = 0; i < months.length; i++) {
    const maxDays = MAX_DAYS_PER_MONTH[months[i]!]!;
    for (let j = 0; j < days.length; j++) {
      if (days[j]! <= maxDays) return true;
    }
  }
  return false;
}

interface TokenSpan {
  lo: number;
  hi: number;
}

function scanTokens(s: string): TokenSpan[] {
  const tokens: TokenSpan[] = [];
  const n = s.length;
  let i = 0;
  while (i < n) {
    while (i < n && isAsciiWhitespace(s.charCodeAt(i))) i++;
    if (i >= n) break;
    const lo = i;
    while (i < n && !isAsciiWhitespace(s.charCodeAt(i))) i++;
    tokens.push({ lo, hi: i });
  }
  return tokens;
}

/**
 * Parse a cron expression into normalized, sorted field arrays.
 * Supports 5-field standard mode strictly matching cron-fast v3.18.0,
 * plus opt-in 6-field seconds and @alias extensions.
 */
export function parseRaw(expression: string, options?: ParseOptions): ParsedCron {
  if (typeof expression !== "string") {
    throw new CronError("EMPTY_EXPRESSION", `Invalid cron expression: "${String(expression)}"`, String(expression));
  }

  const allowSeconds = options?.allowSeconds === true;
  const allowAliases = options?.allowAliases === true;

  let source = expression;
  let tokens = scanTokens(source);

  if (tokens.length === 0) {
    throw new CronError("EMPTY_EXPRESSION", `Invalid cron expression: "${expression}"`, expression);
  }

  if (allowAliases && tokens.length === 1) {
    const first = tokens[0]!;
    if (source.charCodeAt(first.lo) === 64) {
      const aliasKey = source.slice(first.lo, first.hi).toLowerCase();
      const alias = ALIASES[aliasKey];
      if (!alias || (alias.requiresSeconds && !allowSeconds)) {
        throw new CronError(
          "INVALID_ALIAS",
          `Invalid cron expression: "${expression}" - unknown alias "${aliasKey}"`,
          expression,
        );
      }
      source = alias.expr;
      tokens = scanTokens(source);
    }
  }

  const count = tokens.length;
  const hasSeconds = allowSeconds && count === 6;
  const validCount = count === 5 || hasSeconds;
  if (!validCount) {
    throw new CronError(
      "INVALID_FIELD_COUNT",
      `Invalid cron expression: "${expression}" - field count (expected ${allowSeconds ? "5 or 6" : "5"}, got ${count})`,
      expression,
    );
  }

  let offset = 0;
  let second: number[] = SINGLE_ZERO as number[];
  let secondIsWildcard = false;

  if (hasSeconds) {
    const t = tokens[0]!;
    secondIsWildcard = t.hi - t.lo === 1 && source.charCodeAt(t.lo) === 42;
    const parsedSec = secondIsWildcard
      ? (WC_SECOND as number[])
      : parseFieldAt(source, t.lo, t.hi, 0, 59);
    if (!parsedSec) {
      throw new CronError("INVALID_SECOND", `Invalid cron expression: "${expression}" - second`, expression);
    }
    second = parsedSec;
    offset = 1;
  }

  const fieldDefs: readonly {
    code: CronErrorCode;
    label: string;
    min: number;
    max: number;
    names?: Readonly<Record<string, number>>;
  }[] = [
    { code: "INVALID_MINUTE", label: "minute", min: 0, max: 59 },
    { code: "INVALID_HOUR", label: "hour", min: 0, max: 23 },
    { code: "INVALID_DAY", label: "day", min: 1, max: 31 },
    { code: "INVALID_MONTH", label: "month", min: 1, max: 12, names: MONTH_NAMES },
    { code: "INVALID_WEEKDAY", label: "weekday", min: 0, max: 7, names: WEEKDAY_NAMES },
  ];

  const results: number[][] = new Array(5);
  const wildcards: boolean[] = [false, false, false, false, false];

  for (let idx = 0; idx < 5; idx++) {
    const t = tokens[offset + idx]!;
    const def = fieldDefs[idx]!;
    const isWild = t.hi - t.lo === 1 && source.charCodeAt(t.lo) === 42;
    wildcards[idx] = isWild;

    if (isWild) {
      results[idx] =
        idx === 0
          ? (WC_MINUTE as number[])
          : idx === 1
            ? (WC_HOUR as number[])
            : idx === 2
              ? (WC_DAY as number[])
              : idx === 3
                ? (WC_MONTH as number[])
                : (WC_WEEKDAY as number[]);
      continue;
    }

    // Fast path for single-digit / pure-digit token
    let pure = true;
    let val = 0;
    for (let k = t.lo; k < t.hi; k++) {
      const d = source.charCodeAt(k) - 48;
      if (d < 0 || d > 9) {
        pure = false;
        break;
      }
      if (val > 1_000_000_000) {
        val = Number.MAX_SAFE_INTEGER;
      } else {
        val = val * 10 + d;
      }
    }
    if (pure) {
      if (val < def.min || val > def.max) {
        throw new CronError(
          def.code,
          `Invalid cron expression: "${expression}" - ${def.label}`,
          expression,
        );
      }
      if (idx === 3) {
        results[idx] = SINGLETONS[val - 1]! as number[]; // pre-shifted 0-indexed month
      } else if (idx === 4 && val === 7) {
        results[idx] = SINGLETONS[0]! as number[];
      } else {
        results[idx] = SINGLETONS[val]! as number[];
      }
      continue;
    }

    const parsedField = parseFieldAt(source, t.lo, t.hi, def.min, def.max, def.names);
    if (!parsedField) {
      throw new CronError(
        def.code,
        `Invalid cron expression: "${expression}" - ${def.label}`,
        expression,
      );
    }

    if (idx === 3) {
      for (let k = 0; k < parsedField.length; k++) parsedField[k] = parsedField[k]! - 1;
    }
    results[idx] = idx === 4 ? normalizeWeekday(parsedField) : parsedField;
  }

  const parsed: ParsedCron = {
    second,
    minute: results[0]!,
    hour: results[1]!,
    day: results[2]!,
    month: results[3]!,
    weekday: results[4]!,
    secondIsWildcard,
    minuteIsWildcard: wildcards[0]!,
    hourIsWildcard: wildcards[1]!,
    dayIsWildcard: wildcards[2]!,
    monthIsWildcard: wildcards[3]!,
    weekdayIsWildcard: wildcards[4]!,
    hasSeconds,
  };

  if (!hasValidDayMonthCombinations(parsed.day, parsed.month, parsed.dayIsWildcard, parsed.weekdayIsWildcard)) {
    throw new CronError(
      "IMPOSSIBLE_DATE",
      `Invalid cron expression: "${expression}" - impossible day/month`,
      expression,
    );
  }

  return parsed;
}
