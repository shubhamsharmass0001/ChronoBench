import { describe, it, expect, beforeEach } from "vitest";
import fc from "fast-check";
import {
  batchEvaluateParallel,
  batchEvaluateSequential,
  clearCache,
  compile,
  configureCache,
  CronError,
  describe as describeCron,
  getCacheStats,
  isMatch,
  isMatchBaseline,
  isValid,
  nextRun,
  nextRunBaseline,
  parse,
  previousRun,
  previousRunBaseline,
  previousRuns,
} from "../src/index.js";

describe("ChronoBench TypeScript", () => {
  beforeEach(() => {
    clearCache();
    configureCache(1024);
  });

  describe("parser compatibility & error precedence", () => {
    it("parses wildcards and specific values with exact wildcard flags", () => {
      const p = parse("* * * * *");
      expect(p.minute).toHaveLength(60);
      expect(p.hour).toHaveLength(24);
      expect(p.day).toHaveLength(31);
      expect(p.month).toHaveLength(12);
      expect(p.weekday).toHaveLength(7);
      expect(p.dayIsWildcard).toBe(true);
      expect(p.weekdayIsWildcard).toBe(true);

      expect(parse("0 0 1-31 1 0").dayIsWildcard).toBe(false);
      expect(parse("0 0 */1 * *").dayIsWildcard).toBe(false);
    });

    it("handles weekday SUN range promotion & 7->0 normalization", () => {
      expect(parse("0 0 * * MON-SUN").weekday).toEqual([0, 1, 2, 3, 4, 5, 6]);
      expect(parse("0 0 * * sat-sun").weekday).toEqual([0, 6]);
      expect(parse("0 0 * * sun-sun").weekday).toEqual([0]);
      expect(parse("0 0 * * SUN-MON").weekday).toEqual([0, 1]);
      expect(parse("0 0 * * mon-sun/2").weekday).toEqual([0, 1, 3, 5]);
      expect(parse("0 0 * */MAR *").month).toEqual([0, 3, 6, 9]);
      expect(() => parse("* * * * 6-0")).toThrow(CronError);
      expect(() => parse("* * * * FRI-TUE")).toThrow(CronError);
      expect(() => parse("* * * * */SUN")).toThrow(CronError);
    });

    it("enforces field-count precedence and safe integer overflow", () => {
      try {
        parse("60 0 1 1");
        expect.unreachable();
      } catch (e) {
        expect(e).toBeInstanceOf(CronError);
        expect((e as CronError).code).toBe("INVALID_FIELD_COUNT");
      }

      try {
        parse("99999999999999999999 * * * *");
        expect.unreachable();
      } catch (e) {
        expect((e as CronError).code).toBe("INVALID_MINUTE");
      }

      expect(() => parse("0 0\u00a00 1 0")).toThrow(CronError);
      expect(() => parse("0 0 31 2 *")).toThrow(CronError);
      expect(() => parse("0 0 31 2 1")).not.toThrow(); // OR semantics
      expect(() => parse("0 0 29 2 *")).not.toThrow();
    });

    it("supports opt-in seconds and aliases extensions", () => {
      expect(() => parse("@daily")).toThrow(CronError);
      expect(parse("@daily", { allowAliases: true }).hour).toEqual([0]);
      expect(parse("@every_second", { allowAliases: true, allowSeconds: true }).second).toHaveLength(60);
      expect(() => parse("@every_second", { allowAliases: true, allowSeconds: false })).toThrow(CronError);

      const p6 = parse("*/15 0 9 * * mon-fri", { allowSeconds: true });
      expect(p6.hasSeconds).toBe(true);
      expect(p6.second).toEqual([0, 15, 30, 45]);
    });
  });

  describe("scheduling, leap years, and DST", () => {
    it("handles leap year Feb 29 and century non-leap 2100", () => {
      expect(
        nextRun("0 9 29 2 *", { from: new Date("2026-03-01T00:00:00Z") }).toISOString(),
      ).toBe("2028-02-29T09:00:00.000Z");
      expect(
        nextRun("0 9 29 2 *", { from: new Date("2096-03-01T00:00:00Z") }).toISOString(),
      ).toBe("2104-02-29T09:00:00.000Z");
    });

    it("handles half-hour and 45-minute offsets", () => {
      expect(
        nextRun("0 9 * * *", {
          from: new Date("2026-03-15T00:00:00Z"),
          timezone: "Asia/Kolkata",
        }).toISOString(),
      ).toBe("2026-03-15T03:30:00.000Z");

      expect(
        nextRun("0 9 * * *", {
          from: new Date("2026-03-15T00:00:00Z"),
          timezone: "Asia/Kathmandu",
        }).toISOString(),
      ).toBe("2026-03-15T03:15:00.000Z");
    });

    it("resolves DST spring-forward gap and fall-back overlap deterministically", () => {
      // Spring-forward gap: 2026-03-08 02:30 NY -> 03:30 EDT = 07:30Z
      expect(
        nextRun("30 2 * * *", {
          from: new Date("2026-03-08T06:00:00Z"),
          timezone: "America/New_York",
        }).toISOString(),
      ).toBe("2026-03-08T07:30:00.000Z");

      // Fall-back overlap first pass (London)
      expect(
        nextRun("30 1 * * *", {
          from: new Date("2025-10-26T00:00:00Z"),
          timezone: "Europe/London",
        }).toISOString(),
      ).toBe("2025-10-26T00:30:00.000Z");

      // Fall-back overlap second pass when already inside window (NY)
      expect(
        nextRun("30 1 * * *", {
          from: new Date("2026-11-01T06:00:00Z"),
          timezone: "America/New_York",
        }).toISOString(),
      ).toBe("2026-11-01T06:30:00.000Z");

      expect(() =>
        nextRun("0 9 * * *", { from: new Date("2026-03-15T00:00:00Z"), timezone: "Mars/Colony" }),
      ).toThrow(CronError);
    });

    it("matches baseline and optimized implementations", () => {
      const exprs = [
        "* * * * *",
        "*/15 * * * *",
        "0 9 * * 1-5",
        "0,30 8-18 * * *",
        "0 0 31 * *",
        "0 0 29 2 *",
        "0 0 15 1,6,12 1",
      ];
      const from = new Date("2026-01-15T12:34:56Z");
      for (const expr of exprs) {
        expect(nextRun(expr, { from }).toISOString()).toBe(nextRunBaseline(expr, { from }).toISOString());
        expect(previousRun(expr, { from }).toISOString()).toBe(previousRunBaseline(expr, { from }).toISOString());
        expect(isMatch(expr, from)).toBe(isMatchBaseline(expr, from));
        expect(nextRun(expr, { from, timezone: "America/New_York" }).toISOString()).toBe(
          nextRunBaseline(expr, { from, timezone: "America/New_York" }).toISOString(),
        );
      }
    });

    it("handles LRU cache keys with options and search exhaustion", () => {
      configureCache(2);
      expect(isValid("0 9 * * *")).toBe(true);
      expect(isValid("0 9 * * *")).toBe(true);
      expect(isValid("0 10 * * *")).toBe(true);
      expect(isValid("0 11 * * *")).toBe(true);
      const stats = getCacheStats();
      expect(stats.size).toBe(2);
      expect(stats.hits).toBe(1);
      expect(stats.evictions).toBe(1);

      clearCache();
      expect(isValid("@daily", { allowAliases: true })).toBe(true);
      expect(isValid("@daily", { allowAliases: false })).toBe(false);

      expect(() =>
        nextRun("0 0 29 2 *", { from: new Date("2026-03-01T00:00:00Z"), maxIterations: 2 }),
      ).toThrow(CronError);
    });

    it("produces deterministic descriptions and ordered parallel batches", async () => {
      expect(describeCron("*/5 * * * *")).toBe("Every 5 minutes");
      expect(describeCron("0 9 * * 1-5")).toBe("At 9:00 AM, on weekdays");
      expect(describeCron("invalid")).toBe("Invalid cron expression");

      const tasks = Array.from({ length: 120 }, (_, i) => ({
        expression: i % 2 === 0 ? "*/5 * * * *" : "0 9 * * 1-5",
        operation: "next" as const,
        timestamp: "2026-03-15T14:30:00Z",
        timezone: "UTC",
      }));
      const seq = batchEvaluateSequential(tasks);
      const par = await batchEvaluateParallel(tasks, { workers: 2, minTasksForParallel: 50 });
      expect(par).toEqual(seq);
    });
  });

  describe("property-based invariants", () => {
    const validSimpleExprs = fc.constantFrom(
      "* * * * *",
      "*/5 * * * *",
      "0 9 * * 1-5",
      "0,15,30,45 9-17 * * mon-fri",
      "0 0 1 * *",
      "0 0 29 2 *",
      "0 12 15 1,6,12 1",
    );

    it("nextRuns are strictly increasing and satisfy the expression", () => {
      fc.assert(
        fc.property(
          validSimpleExprs,
          fc.integer({ min: 946684800000, max: 2051222400000 }),
          (expr, epochMs) => {
            const from = new Date(epochMs);
            const compiled = compile(expr);
            const runs = compiled.nextRuns(5, { from });
            expect(runs.length).toBe(5);
            for (let i = 0; i < runs.length; i++) {
              const r = runs[i]!;
              expect(r.getTime()).toBeGreaterThan(from.getTime());
              expect(compiled.isMatch(r)).toBe(true);
              if (i > 0) expect(r.getTime()).toBeGreaterThan(runs[i - 1]!.getTime());
            }
          },
        ),
        { numRuns: 100 },
      );
    });

    it("previousRuns are strictly decreasing and cached equals uncached", () => {
      fc.assert(
        fc.property(
          validSimpleExprs,
          fc.integer({ min: 946684800000, max: 2051222400000 }),
          (expr, epochMs) => {
            const from = new Date(epochMs);
            const runs = previousRuns(expr, 5, { from });
            const uncached = previousRuns(expr, 5, { from, useCache: false });
            expect(runs.map((d) => d.getTime())).toEqual(uncached.map((d) => d.getTime()));
            for (let i = 0; i < runs.length; i++) {
              expect(runs[i]!.getTime()).toBeLessThan(from.getTime());
              expect(isMatch(expr, runs[i]!)).toBe(true);
              if (i > 0) expect(runs[i]!.getTime()).toBeLessThan(runs[i - 1]!.getTime());
            }
          },
        ),
        { numRuns: 100 },
      );
    });
  });
});
