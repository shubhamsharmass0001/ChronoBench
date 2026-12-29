import { performance } from "node:perf_hooks";
import {
  batchEvaluateParallel,
  batchEvaluateSequential,
  clearCache,
  compile,
  getCacheStats,
  nextRun,
  nextRunBaseline,
  parseBaseline,
} from "../implementations/typescript/dist/index.js";

const EXPRS = [
  "* * * * *",
  "*/5 * * * *",
  "0 9 * * 1-5",
  "0,15,30,45 9-17 * * mon-fri",
  "30 2 15 jan,jun,dec *",
  "0 0 29 2 *",
  "0 12 31 * *",
  "*/15 */6 * * *",
  "0 0 1 1 *",
  "5 4 * * sun",
];

const REF_DATE = new Date("2026-03-15T14:30:00Z");
const TZ_NY = "America/New_York";

function percentile(sorted, p) {
  if (sorted.length === 0) return 0;
  const idx = Math.min(sorted.length - 1, Math.floor(p * (sorted.length - 1)));
  return sorted[idx];
}

function measure(name, count, warmup, fn, cacheHitRate = 0) {
  for (let i = 0; i < warmup; i++) fn(i);
  const stride = Math.max(1, Math.floor(count / 20000));
  const samples = [];
  const t0 = performance.now();
  for (let i = 0; i < count; i++) {
    if (i % stride === 0) {
      const s0 = performance.now();
      fn(i);
      samples.push((performance.now() - s0) * 1000);
    } else {
      fn(i);
    }
  }
  const totalMs = performance.now() - t0;
  samples.sort((a, b) => a - b);
  return {
    benchmark: name,
    count,
    total_ms: Number(totalMs.toFixed(3)),
    throughput_ops_s: Number((totalMs > 0 ? count / (totalMs / 1000) : 0).toFixed(1)),
    avg_us: Number(((totalMs * 1000) / count).toFixed(4)),
    p50_us: Number(percentile(samples, 0.5).toFixed(4)),
    p95_us: Number(percentile(samples, 0.95).toFixed(4)),
    p99_us: Number(percentile(samples, 0.99).toFixed(4)),
    cache_hit_rate: Number(cacheHitRate.toFixed(4)),
  };
}

async function main() {
  const args = process.argv.slice(2);
  let count = 10000;
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--count" && args[i + 1]) count = Number(args[i + 1]);
  }
  const warmup = Math.min(500, Math.max(50, Math.floor(count / 20)));
  const tzCount = Math.min(count, 10000);
  const blTzCount = Math.min(count, 2000); // uncached toLocaleString is slow
  let sink = 0;

  const results = [];

  results.push(
    measure("ts_baseline_parse", count, warmup, (i) => {
      sink += parseBaseline(EXPRS[i % EXPRS.length]).minute.length;
    }),
  );
  results.push(
    measure("ts_baseline_next_utc", count, warmup, (i) => {
      sink += nextRunBaseline(EXPRS[i % EXPRS.length], { from: REF_DATE }).getTime();
    }),
  );
  results.push(
    measure("ts_baseline_next_tz", blTzCount, Math.min(50, warmup), (i) => {
      sink += nextRunBaseline(EXPRS[i % EXPRS.length], { from: REF_DATE, timezone: TZ_NY }).getTime();
    }),
  );

  clearCache();
  results.push(
    measure("ts_opt_parse_nocache", count, warmup, (i) => {
      sink += compile(EXPRS[i % EXPRS.length], { useCache: false }).firstMinute;
    }),
  );

  clearCache();
  const rCached = measure("ts_opt_parse_cached", count, 0, (i) => {
    sink += compile(EXPRS[i % EXPRS.length], { useCache: true }).firstMinute;
  });
  rCached.cache_hit_rate = Number(getCacheStats().hitRate.toFixed(4));
  results.push(rCached);

  const precompiled = compile("0,15,30,45 9-17 * * mon-fri");
  results.push(
    measure("ts_opt_next_compiled_utc", count, warmup, () => {
      sink += precompiled.nextRun({ from: REF_DATE }).getTime();
    }),
  );

  clearCache();
  const rOptUtc = measure("ts_opt_next_utc", count, warmup, (i) => {
    sink += nextRun(EXPRS[i % EXPRS.length], { from: REF_DATE }).getTime();
  });
  rOptUtc.cache_hit_rate = Number(getCacheStats().hitRate.toFixed(4));
  results.push(rOptUtc);

  results.push(
    measure("ts_opt_next_tz", tzCount, Math.min(100, warmup), (i) => {
      sink += nextRun(EXPRS[i % EXPRS.length], { from: REF_DATE, timezone: TZ_NY }).getTime();
    }),
  );

  const batchN = Math.min(count, 10000);
  const tasks = Array.from({ length: batchN }, (_, i) => ({
    expression: EXPRS[i % EXPRS.length],
    operation: "next",
    timestamp: "2026-03-15T14:30:00Z",
    timezone: TZ_NY,
  }));
  const s0 = performance.now();
  const seqRes = batchEvaluateSequential(tasks);
  const s1 = performance.now();
  const parRes = await batchEvaluateParallel(tasks, { workers: 4, minTasksForParallel: 500 });
  const s2 = performance.now();
  sink += seqRes.length + parRes.length;
  const seqMs = s1 - s0;
  const parMs = s2 - s1;
  results.push({
    benchmark: "ts_batch_seq_tz",
    count: batchN,
    total_ms: Number(seqMs.toFixed(3)),
    throughput_ops_s: Number((batchN / (seqMs / 1000)).toFixed(1)),
    avg_us: Number(((seqMs * 1000) / batchN).toFixed(4)),
    p50_us: 0,
    p95_us: 0,
    p99_us: 0,
    cache_hit_rate: 0,
  });
  results.push({
    benchmark: "ts_batch_par4_tz",
    count: batchN,
    total_ms: Number(parMs.toFixed(3)),
    throughput_ops_s: Number((batchN / (parMs / 1000)).toFixed(1)),
    avg_us: Number(((parMs * 1000) / batchN).toFixed(4)),
    p50_us: 0,
    p95_us: 0,
    p99_us: 0,
    cache_hit_rate: 0,
  });

  if (sink === -1) console.error(sink);
  console.log(JSON.stringify(results, null, 2));
}

main();
