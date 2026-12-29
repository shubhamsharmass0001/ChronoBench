"""Unified benchmark runner & reporter for ChronoBench.

Compares:
- Original reference kbilkis/cron-fast v3.18.0 (Node.js via tsx)
- TypeScript baseline & optimized
- Python baseline & optimized
- C++20 baseline & optimized

Exports CSV, JSON, HTML, Markdown, and Matplotlib PNG charts into reports/.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import psutil

from chronobench import (
    BatchTask,
    batch_evaluate_parallel,
    batch_evaluate_sequential,
    clear_cache,
    compile_cron,
    get_cache_stats,
    next_run_baseline_ms,
    parse_baseline,
)
from chronobench.timezone_utils import parse_iso_timestamp

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
REF_REPO = Path(r"C:\Users\user\.gemini\antigravity\brain\67df5e69-c3a7-4ea4-81d8-eee99895e0e2\scratch\cron-fast")

EXPRS = [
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
]
REF_ISO = "2026-03-15T14:30:00Z"
REF_MS = parse_iso_timestamp(REF_ISO)
TZ_NY = "America/New_York"


def _run_env() -> dict[str, str]:
    env = dict(os.environ)
    ucrt = Path(r"C:\msys64\ucrt64\bin")
    if ucrt.exists():
        env["PATH"] = f"{ucrt}{os.pathsep}{env.get('PATH', '')}"
    return env


def _pct(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(p * (len(sorted_vals) - 1)))
    return sorted_vals[idx]


def _measure_py(name: str, count: int, warmup: int, fn: Any, cache_hit_rate: float = 0.0) -> dict[str, Any]:
    for i in range(warmup):
        fn(i)
    stride = max(1, count // 20000)
    samples: list[float] = []
    t0 = time.perf_counter()
    for i in range(count):
        if i % stride == 0:
            s0 = time.perf_counter()
            fn(i)
            samples.append((time.perf_counter() - s0) * 1_000_000.0)
        else:
            fn(i)
    total_ms = (time.perf_counter() - t0) * 1000.0
    samples.sort()
    return {
        "benchmark": name,
        "count": count,
        "total_ms": round(total_ms, 3),
        "throughput_ops_s": round(count / (total_ms / 1000.0), 1) if total_ms > 0 else 0.0,
        "avg_us": round((total_ms * 1000.0) / count, 4),
        "p50_us": round(_pct(samples, 0.50), 4),
        "p95_us": round(_pct(samples, 0.95), 4),
        "p99_us": round(_pct(samples, 0.99), 4),
        "cache_hit_rate": round(cache_hit_rate, 4),
    }


def bench_python(count: int) -> list[dict[str, Any]]:
    warmup = min(500, max(50, count // 20))
    tz_count = min(count, 10000)
    bl_tz_count = min(count, 5000)
    results: list[dict[str, Any]] = []
    sink = 0

    def _bl_parse(i: int) -> None:
        nonlocal sink
        sink += len(parse_baseline(EXPRS[i % len(EXPRS)]).minute)

    def _bl_next_utc(i: int) -> None:
        nonlocal sink
        sink += next_run_baseline_ms(EXPRS[i % len(EXPRS)], REF_MS)

    def _bl_next_tz(i: int) -> None:
        nonlocal sink
        sink += next_run_baseline_ms(EXPRS[i % len(EXPRS)], REF_MS, TZ_NY)

    results.append(_measure_py("py_baseline_parse", count, warmup, _bl_parse))
    results.append(_measure_py("py_baseline_next_utc", count, warmup, _bl_next_utc))
    results.append(_measure_py("py_baseline_next_tz", bl_tz_count, min(50, warmup), _bl_next_tz))

    clear_cache()

    def _opt_parse_nocache(i: int) -> None:
        nonlocal sink
        sink += compile_cron(EXPRS[i % len(EXPRS)], use_cache=False).first_minute

    results.append(_measure_py("py_opt_parse_nocache", count, warmup, _opt_parse_nocache))

    clear_cache()

    def _opt_parse_cached(i: int) -> None:
        nonlocal sink
        sink += compile_cron(EXPRS[i % len(EXPRS)], use_cache=True).first_minute

    r_cached = _measure_py("py_opt_parse_cached", count, 0, _opt_parse_cached)
    r_cached["cache_hit_rate"] = round(get_cache_stats().hit_rate, 4)
    results.append(r_cached)

    precompiled = compile_cron("0,15,30,45 9-17 * * mon-fri")

    def _opt_compiled_utc(i: int) -> None:
        nonlocal sink
        sink += precompiled.next_from_ms(REF_MS)

    results.append(_measure_py("py_opt_next_compiled_utc", count, warmup, _opt_compiled_utc))

    clear_cache()

    def _opt_next_utc(i: int) -> None:
        nonlocal sink
        sink += compile_cron(EXPRS[i % len(EXPRS)], use_cache=True).next_from_ms(REF_MS)

    r_utc = _measure_py("py_opt_next_utc", count, warmup, _opt_next_utc)
    r_utc["cache_hit_rate"] = round(get_cache_stats().hit_rate, 4)
    results.append(r_utc)

    def _opt_next_tz(i: int) -> None:
        nonlocal sink
        sink += compile_cron(EXPRS[i % len(EXPRS)], use_cache=True).next_from_ms(REF_MS, TZ_NY)

    results.append(_measure_py("py_opt_next_tz", tz_count, min(100, warmup), _opt_next_tz))

    batch_n = min(count, 10000)
    tasks = [
        BatchTask(expression=EXPRS[i % len(EXPRS)], operation="next", timestamp=REF_ISO, timezone=TZ_NY)
        for i in range(batch_n)
    ]
    s0 = time.perf_counter()
    _ = batch_evaluate_sequential(tasks)
    seq_ms = (time.perf_counter() - s0) * 1000.0
    s1 = time.perf_counter()
    _ = batch_evaluate_parallel(tasks, max_workers=4)
    par_ms = (time.perf_counter() - s1) * 1000.0
    results.append({
        "benchmark": "py_batch_seq_tz", "count": batch_n, "total_ms": round(seq_ms, 3),
        "throughput_ops_s": round(batch_n / (seq_ms / 1000.0), 1), "avg_us": round(seq_ms * 1000.0 / batch_n, 4),
        "p50_us": 0.0, "p95_us": 0.0, "p99_us": 0.0, "cache_hit_rate": 0.0,
    })
    results.append({
        "benchmark": "py_batch_par4_tz", "count": batch_n, "total_ms": round(par_ms, 3),
        "throughput_ops_s": round(batch_n / (par_ms / 1000.0), 1), "avg_us": round(par_ms * 1000.0 / batch_n, 4),
        "p50_us": 0.0, "p95_us": 0.0, "p99_us": 0.0, "cache_hit_rate": 0.0,
    })
    _ = sink
    return results


def bench_reference_cron_fast(count: int) -> list[dict[str, Any]]:
    if not (REF_REPO / "src" / "index.ts").exists():
        return []
    src_url = (REF_REPO / "src" / "index.ts").resolve().as_uri()
    tz_count = min(count, 2000)
    script = f"""
import {{ performance }} from "node:perf_hooks";
import {{ parse, nextRun }} from "{src_url}";
const EXPRS = {json.dumps(EXPRS)};
const REF = new Date("{REF_ISO}");
const TZ = "{TZ_NY}";
function run(name, n, warm, fn) {{
  for (let i = 0; i < warm; i++) fn(i);
  const t0 = performance.now();
  for (let i = 0; i < n; i++) fn(i);
  const ms = performance.now() - t0;
  return {{ benchmark: name, count: n, total_ms: Number(ms.toFixed(3)), throughput_ops_s: Number((n / (ms / 1000)).toFixed(1)), avg_us: Number(((ms * 1000) / n).toFixed(4)), p50_us: 0, p95_us: 0, p99_us: 0, cache_hit_rate: 0 }};
}}
let sink = 0;
const out = [
  run("ref_cronfast_parse", {count}, 200, (i) => {{ sink += parse(EXPRS[i % EXPRS.length]).minute.length; }}),
  run("ref_cronfast_next_utc", {count}, 200, (i) => {{ sink += nextRun(EXPRS[i % EXPRS.length], {{ from: REF }}).getTime(); }}),
  run("ref_cronfast_next_tz", {tz_count}, 50, (i) => {{ sink += nextRun(EXPRS[i % EXPRS.length], {{ from: REF, timezone: TZ }}).getTime(); }}),
];
if (sink === -1) console.error(sink);
console.log(JSON.stringify(out));
"""
    drv = ROOT / "benchmarks" / "_ref_bench.mts"
    drv.write_text(script, encoding="utf-8")
    tsx_bin = str(ROOT / "implementations" / "typescript" / "node_modules" / ".bin" / "tsx.cmd")
    try:
        proc = subprocess.run([tsx_bin, str(drv)], capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(proc.stdout)
    finally:
        drv.unlink(missing_ok=True)


def _df_to_md(frame: pd.DataFrame) -> str:
    cols = list(frame.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in frame.iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
    return "\n".join(lines)


def generate_charts(df: pd.DataFrame) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    # 1. Throughput comparison for 10k workload (Parse, Next UTC, Next Compiled, Next TZ)
    sub10 = df[df["workload"] == 10000] if "workload" in df.columns else df

    def _bar_chart(rows: pd.DataFrame, title: str, filename: str, color: str) -> None:
        if rows.empty:
            return
        fig, ax = plt.subplots(figsize=(10, 5.2))
        labels = rows["benchmark"].tolist()
        vals = rows["throughput_ops_s"].tolist()
        bars = ax.barh(labels, vals, color=color)
        ax.set_xlabel("Throughput (ops/sec)")
        ax.set_title(title)
        ax.set_xscale("log")
        ax.invert_yaxis()
        ax.grid(axis="x", linestyle="--", alpha=0.5)
        for bar, v in zip(bars, vals):
            ax.text(v * 1.08, bar.get_y() + bar.get_height() / 2, f"{v:,.0f}", va="center", fontsize=8)
        plt.tight_layout()
        fig.savefig(REPORTS_DIR / filename, dpi=150)
        plt.close(fig)

    parse_rows = sub10[sub10["benchmark"].str.contains("parse")]
    _bar_chart(parse_rows, "ChronoBench Parsing Throughput (10,000 Expressions, Log Scale)", "chart_parse_throughput.png", "#2563eb")

    sched_rows = sub10[sub10["benchmark"].str.contains("next_utc|next_compiled")]
    _bar_chart(sched_rows, "ChronoBench Next-Run UTC Throughput (10,000 Expressions, Log Scale)", "chart_next_utc_throughput.png", "#059669")

    tz_rows = sub10[sub10["benchmark"].str.contains("next_tz|batch")]
    _bar_chart(tz_rows, "ChronoBench Timezone & Batch Throughput (America/New_York, Log Scale)", "chart_tz_batch_throughput.png", "#d97706")


def main() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    workloads = [1000, 10000, 100000]
    all_rows: list[dict[str, Any]] = []

    cpp_bench = str(ROOT / "implementations" / "cpp" / "build" / "chronobench_bench.exe")
    ts_bench = str(ROOT / "benchmarks" / "bench_ts.mjs")

    for w in workloads:
        print(f"Running workload n={w:,}...")
        # C++
        cpp_proc = subprocess.run([cpp_bench, "--count", str(w), "--mode", "both"], capture_output=True, text=True, env=_run_env(), check=True)
        for r in json.loads(cpp_proc.stdout):
            r["workload"] = w
            r["language"] = "cpp"
            all_rows.append(r)

        # TypeScript
        ts_proc = subprocess.run(["node", ts_bench, "--count", str(w)], capture_output=True, text=True, env=_run_env(), check=True)
        for r in json.loads(ts_proc.stdout):
            r["workload"] = w
            r["language"] = "typescript"
            all_rows.append(r)

        # Python
        for r in bench_python(w):
            r["workload"] = w
            r["language"] = "python"
            all_rows.append(r)

        # Reference cron-fast (run on 1k and 10k; 100k is slow only for TZ)
        if w <= 10000:
            for r in bench_reference_cron_fast(w):
                r["workload"] = w
                r["language"] = "reference"
                all_rows.append(r)

    # Extra 1,000,000-expression C++20 optimized benchmark
    print("Running workload n=1,000,000 (C++20 optimized)...")
    cpp_1m = subprocess.run([cpp_bench, "--count", "1000000", "--mode", "optimized"], capture_output=True, text=True, env=_run_env(), check=True)
    for r in json.loads(cpp_1m.stdout):
        r["workload"] = 1_000_000
        r["language"] = "cpp"
        all_rows.append(r)

    hardware = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "processor": platform.processor(),
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "ram_gb": round(psutil.virtual_memory().total / (1024**3), 2),
        "python_version": platform.python_version(),
        "node_version": subprocess.check_output(["node", "--version"], text=True).strip(),
    }

    df = pd.DataFrame(all_rows)
    df.to_csv(REPORTS_DIR / "benchmarks.csv", index=False)
    (REPORTS_DIR / "benchmarks.json").write_text(json.dumps({"hardware": hardware, "results": all_rows}, indent=2), encoding="utf-8")

    # Markdown report
    sub10 = df[df["workload"] == 10000][["benchmark", "count", "throughput_ops_s", "avg_us", "p50_us", "p95_us", "p99_us", "cache_hit_rate"]]
    md = [
        "# ChronoBench Performance Benchmarks",
        "",
        "## Hardware & Environment",
        "",
        f"- **OS:** {hardware['os']}",
        f"- **CPU:** {hardware['processor']} ({hardware['physical_cores']}C / {hardware['logical_cores']}T)",
        f"- **RAM:** {hardware['ram_gb']} GB",
        f"- **Python:** {hardware['python_version']}",
        f"- **Node.js:** {hardware['node_version']}",
        "",
        "## Workload: 10,000 Expressions",
        "",
        _df_to_md(sub10),
        "",
        "## Workload: 1,000,000 Expressions (C++20 Optimized)",
        "",
        _df_to_md(df[df["workload"] == 1000000][["benchmark", "count", "total_ms", "throughput_ops_s", "avg_us", "p95_us", "p99_us", "cache_hit_rate"]]),
    ]
    (REPORTS_DIR / "benchmarks.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # HTML report
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>ChronoBench Benchmarks</title>
<style>body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;}}
table{{border-collapse:collapse;width:100%;margin:1rem 0;}}th,td{{border:1px solid #d1d5db;padding:6px 10px;text-align:right;}}
th:first-child,td:first-child{{text-align:left;}}th{{background:#f3f4f6;}}img{{max-width:100%;margin:1rem 0;}}</style></head>
<body><h1>ChronoBench Performance Benchmarks</h1>
<p><b>OS:</b> {hardware['os']} | <b>CPU:</b> {hardware['physical_cores']}C/{hardware['logical_cores']}T | <b>RAM:</b> {hardware['ram_gb']} GB | <b>Python:</b> {hardware['python_version']} | <b>Node:</b> {hardware['node_version']}</p>
<h2>10,000-Expression Comparison</h2>
{sub10.to_html(index=False)}
<h2>Charts</h2>
<img src="chart_parse_throughput.png" alt="Parse Throughput">
<img src="chart_next_utc_throughput.png" alt="Next UTC Throughput">
<img src="chart_tz_batch_throughput.png" alt="Timezone & Batch Throughput">
</body></html>"""
    (REPORTS_DIR / "benchmarks.html").write_text(html, encoding="utf-8")

    generate_charts(df)
    print(f"Benchmarks complete! Exported CSV/JSON/MD/HTML/PNG to {REPORTS_DIR}")


if __name__ == "__main__":
    main()
