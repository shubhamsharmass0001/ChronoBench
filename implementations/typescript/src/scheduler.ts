import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { Worker } from "node:worker_threads";
import os from "node:os";
import { CronLRUCache } from "./cache.js";
import { CompiledCron } from "./compiled.js";
import { CronError } from "./errors.js";
import { parseRaw } from "./parser.js";
import type {
  BatchResult,
  BatchTask,
  CacheStats,
  CronOptions,
  ParseOptions,
  ParsedCron,
} from "./types.js";

const DEFAULT_CACHE = new CronLRUCache<CompiledCron>(1024);

export function configureCache(maxSize: number): void {
  DEFAULT_CACHE.setMaxSize(maxSize);
}

export function clearCache(): void {
  DEFAULT_CACHE.clear();
}

export function getCacheStats(): CacheStats {
  return DEFAULT_CACHE.stats();
}

export function compile(
  expression: string,
  options?: ParseOptions & { useCache?: boolean },
): CompiledCron {
  const useCache = options?.useCache !== false;
  if (useCache) {
    const key = CronLRUCache.makeKey(expression, options);
    const cached = DEFAULT_CACHE.get(key);
    if (cached !== undefined) return cached;
    const compiled = new CompiledCron(expression, parseRaw(expression, options));
    DEFAULT_CACHE.set(key, compiled);
    return compiled;
  }
  return new CompiledCron(expression, parseRaw(expression, options));
}

export function parse(expression: string, options?: ParseOptions & { useCache?: boolean }): ParsedCron {
  return compile(expression, options).parsed;
}

export function isValid(expression: string, options?: ParseOptions & { useCache?: boolean }): boolean {
  try {
    compile(expression, options);
    return true;
  } catch {
    return false;
  }
}

export function nextRun(expression: string, options?: CronOptions): Date {
  return compile(expression, options).nextRun(options);
}

export function previousRun(expression: string, options?: CronOptions): Date {
  return compile(expression, options).previousRun(options);
}

export function nextRuns(expression: string, count: number, options?: CronOptions): Date[] {
  return compile(expression, options).nextRuns(count, options);
}

export function previousRuns(expression: string, count: number, options?: CronOptions): Date[] {
  return compile(expression, options).previousRuns(count, options);
}

export function isMatch(expression: string, date: Date, options?: CronOptions): boolean {
  return compile(expression, options).isMatch(date, options);
}

export function executeBatchTask(task: BatchTask, index: number): BatchResult {
  try {
    const parseOpts: ParseOptions = {
      allowSeconds: task.allowSeconds,
      allowAliases: task.allowAliases,
    };
    const from = task.timestamp !== undefined ? new Date(task.timestamp) : undefined;
    if (from !== undefined && Number.isNaN(from.getTime())) {
      throw new CronError("INVALID_TIMESTAMP", `Invalid timestamp: "${task.timestamp}"`, task.expression);
    }
    const cronOpts: CronOptions = {
      ...parseOpts,
      timezone: task.timezone,
      from,
      maxIterations: task.maxIterations,
    };

    switch (task.operation) {
      case "validate":
        return { index, ok: true, valid: isValid(task.expression, parseOpts) };
      case "parse":
        compile(task.expression, parseOpts);
        return { index, ok: true };
      case "describe":
        return { index, ok: true, description: compile(task.expression, parseOpts).describe() };
      case "match": {
        if (from === undefined) {
          throw new CronError("INVALID_TIMESTAMP", "match requires timestamp", task.expression);
        }
        return { index, ok: true, matched: isMatch(task.expression, from, cronOpts) };
      }
      case "next": {
        const d = nextRun(task.expression, cronOpts);
        return { index, ok: true, timestamps: [d.toISOString()] };
      }
      case "prev": {
        const d = previousRun(task.expression, cronOpts);
        return { index, ok: true, timestamps: [d.toISOString()] };
      }
      case "next_n": {
        const ds = nextRuns(task.expression, task.count ?? 1, cronOpts);
        return { index, ok: true, timestamps: ds.map((d) => d.toISOString()) };
      }
      case "prev_n": {
        const ds = previousRuns(task.expression, task.count ?? 1, cronOpts);
        return { index, ok: true, timestamps: ds.map((d) => d.toISOString()) };
      }
      default:
        throw new CronError("INVALID_OPERATION", `Unknown operation: "${String(task.operation)}"`, task.expression);
    }
  } catch (err) {
    if (err instanceof CronError) {
      return { index, ok: false, errorCode: err.code, errorMessage: err.message };
    }
    return { index, ok: false, errorCode: "INTERNAL_ERROR", errorMessage: String(err) };
  }
}

export function batchEvaluateSequential(tasks: readonly BatchTask[]): BatchResult[] {
  const results: BatchResult[] = new Array(tasks.length);
  for (let i = 0; i < tasks.length; i++) {
    results[i] = executeBatchTask(tasks[i]!, i);
  }
  return results;
}

export interface ParallelBatchOptions {
  workers?: number;
  minTasksForParallel?: number;
}

/**
 * Evaluate a large batch across Node worker_threads while preserving deterministic ordering.
 */
export async function batchEvaluateParallel(
  tasks: readonly BatchTask[],
  options?: ParallelBatchOptions,
): Promise<BatchResult[]> {
  const minTasks = options?.minTasksForParallel ?? 500;
  const maxWorkers = options?.workers ?? Math.max(1, Math.min(os.cpus().length, 8));
  if (tasks.length < minTasks || maxWorkers <= 1) {
    return batchEvaluateSequential(tasks);
  }

  const workerCount = Math.min(maxWorkers, tasks.length);
  const chunkSize = Math.ceil(tasks.length / workerCount);
  const directUrl = new URL("./worker.js", import.meta.url);
  const distUrl = new URL("../dist/worker.js", import.meta.url);
  const workerUrl = existsSync(fileURLToPath(directUrl))
    ? directUrl
    : existsSync(fileURLToPath(distUrl))
      ? distUrl
      : null;
  if (workerUrl === null) {
    return batchEvaluateSequential(tasks);
  }

  // Only spawn threads if compiled worker.js exists (e.g., dist/ build).
  let promises: Promise<BatchResult[]>[];
  try {
    promises = [];
    for (let w = 0; w < workerCount; w++) {
      const start = w * chunkSize;
      if (start >= tasks.length) break;
      const slice = tasks.slice(start, start + chunkSize);
      promises.push(
        new Promise<BatchResult[]>((resolve, reject) => {
          const worker = new Worker(workerUrl, { workerData: { tasks: slice, offset: start } });
          worker.once("message", (msg: BatchResult[]) => {
            void worker.terminate();
            resolve(msg);
          });
          worker.once("error", reject);
          worker.once("exit", (code) => {
            if (code !== 0) reject(new Error(`Worker exited with code ${code}`));
          });
        }),
      );
    }
  } catch {
    return batchEvaluateSequential(tasks);
  }

  const chunks = await Promise.all(promises);
  const ordered: BatchResult[] = new Array(tasks.length);
  for (const chunk of chunks) {
    for (const item of chunk) {
      ordered[item.index] = item;
    }
  }
  return ordered;
}
