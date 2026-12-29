import readline from "node:readline";
import {
  isMatchBaseline,
  isValidBaseline,
  nextRunBaseline,
  nextRunsBaseline,
  parseBaseline,
  previousRunBaseline,
  previousRunsBaseline,
} from "./baseline.js";
import { describe } from "./describe.js";
import { CronError } from "./errors.js";
import { compile, isMatch, isValid, nextRun, nextRuns, previousRun, previousRuns } from "./scheduler.js";
import type { CronOptions, JsonlRequest, JsonlResponse } from "./types.js";

function parseIsoStrict(value: string | null | undefined, expr: string): Date | undefined {
  if (value === undefined || value === null) return undefined;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) {
    throw new CronError("INVALID_TIMESTAMP", `Invalid ISO timestamp: "${value}"`, expr);
  }
  return d;
}

function handleRequest(req: JsonlRequest, mode: "baseline" | "optimized"): JsonlResponse {
  const start = process.hrtime.bigint();
  const base: JsonlResponse = {
    id: req.id,
    ok: false,
    timestamps: [],
    error_code: null,
    error_message: null,
    metadata: {
      language: "typescript",
      mode,
      elapsed_us: 0,
    },
  };

  try {
    const opts = req.options ?? {};
    const parseOpts = {
      allowSeconds: opts.allowSeconds === true,
      allowAliases: opts.allowAliases === true,
    };
    const from = parseIsoStrict(req.timestamp, req.expression);
    const cronOpts: CronOptions = {
      ...parseOpts,
      timezone: req.timezone ?? undefined,
      from,
      maxIterations: opts.maxIterations,
      useCache: opts.useCache,
    };
    const count = req.count ?? 1;
    const baseline = mode === "baseline";

    switch (req.operation) {
      case "validate": {
        const valid = baseline ? isValidBaseline(req.expression, parseOpts) : isValid(req.expression, parseOpts);
        base.ok = true;
        base.valid = valid;
        break;
      }
      case "parse": {
        const parsed = baseline
          ? parseBaseline(req.expression, parseOpts)
          : compile(req.expression, { ...parseOpts, useCache: opts.useCache }).parsed;
        base.ok = true;
        base.parsed = {
          minute: parsed.minute,
          hour: parsed.hour,
          day: parsed.day,
          month: parsed.month,
          weekday: parsed.weekday,
          second: parsed.hasSeconds ? parsed.second : undefined,
          hasSeconds: parsed.hasSeconds,
          minuteIsWildcard: parsed.minuteIsWildcard,
          hourIsWildcard: parsed.hourIsWildcard,
          dayIsWildcard: parsed.dayIsWildcard,
          monthIsWildcard: parsed.monthIsWildcard,
          weekdayIsWildcard: parsed.weekdayIsWildcard,
        };
        break;
      }
      case "describe": {
        base.ok = true;
        base.description = describe(req.expression, parseOpts);
        break;
      }
      case "match": {
        if (!from) {
          throw new CronError("INVALID_TIMESTAMP", "match operation requires timestamp", req.expression);
        }
        const matched = baseline
          ? isMatchBaseline(req.expression, from, cronOpts)
          : isMatch(req.expression, from, cronOpts);
        base.ok = true;
        base.matched = matched;
        break;
      }
      case "next": {
        const d = baseline ? nextRunBaseline(req.expression, cronOpts) : nextRun(req.expression, cronOpts);
        base.ok = true;
        base.timestamps = [d.toISOString()];
        break;
      }
      case "prev": {
        const d = baseline ? previousRunBaseline(req.expression, cronOpts) : previousRun(req.expression, cronOpts);
        base.ok = true;
        base.timestamps = [d.toISOString()];
        break;
      }
      case "next_n": {
        const ds = baseline
          ? nextRunsBaseline(req.expression, count, cronOpts)
          : nextRuns(req.expression, count, cronOpts);
        base.ok = true;
        base.timestamps = ds.map((d) => d.toISOString());
        break;
      }
      case "prev_n": {
        const ds = baseline
          ? previousRunsBaseline(req.expression, count, cronOpts)
          : previousRuns(req.expression, count, cronOpts);
        base.ok = true;
        base.timestamps = ds.map((d) => d.toISOString());
        break;
      }
      default:
        throw new CronError("INVALID_OPERATION", `Unsupported operation: "${String(req.operation)}"`, req.expression);
    }
  } catch (err) {
    base.ok = false;
    delete base.matched;
    delete base.valid;
    delete base.description;
    delete base.parsed;
    base.timestamps = [];
    if (err instanceof CronError) {
      base.error_code = err.code;
      base.error_message = err.message;
    } else {
      base.error_code = "INTERNAL_ERROR";
      base.error_message = err instanceof Error ? err.message : String(err);
    }
  }

  base.metadata.elapsed_us = Number(process.hrtime.bigint() - start) / 1000;
  return base;
}

function main(): void {
  const args = process.argv.slice(2);
  let mode: "baseline" | "optimized" = "optimized";
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--mode" && args[i + 1]) {
      const m = args[i + 1]!;
      if (m === "baseline" || m === "optimized") mode = m;
    }
  }

  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  rl.on("line", (line) => {
    const trimmed = line.trim();
    if (trimmed.length === 0) return;
    try {
      const req = JSON.parse(trimmed) as JsonlRequest;
      process.stdout.write(`${JSON.stringify(handleRequest(req, mode))}\n`);
    } catch (err) {
      const resp: JsonlResponse = {
        ok: false,
        timestamps: [],
        error_code: "INTERNAL_ERROR",
        error_message: `Invalid JSON input: ${err instanceof Error ? err.message : String(err)}`,
        metadata: { language: "typescript", mode, elapsed_us: 0 },
      };
      process.stdout.write(`${JSON.stringify(resp)}\n`);
    }
  });
}

main();
