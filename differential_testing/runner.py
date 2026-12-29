"""Cross-language differential testing engine over standardized JSONL."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from generator import generate_cases, write_jsonl

ROOT = Path(__file__).resolve().parent.parent


def _default_targets() -> dict[str, list[str]]:
    py = sys.executable
    ts_cli = str(ROOT / "implementations" / "typescript" / "dist" / "cli.js")
    cpp_cli = str(ROOT / "implementations" / "cpp" / "build" / "chronobench_cli.exe")
    if not Path(cpp_cli).exists():
        alt = ROOT / "implementations" / "cpp" / "build" / "chronobench_cli"
        cpp_cli = str(alt)
    return {
        "ts_opt": ["node", ts_cli, "--mode", "optimized"],
        "ts_base": ["node", ts_cli, "--mode", "baseline"],
        "py_opt": [py, "-m", "chronobench.cli", "--mode", "optimized"],
        "py_base": [py, "-m", "chronobench.cli", "--mode", "baseline"],
        "cpp_opt": [cpp_cli, "--mode", "optimized"],
        "cpp_base": [cpp_cli, "--mode", "baseline"],
    }


def _normalize_response(resp: dict[str, Any], op: str) -> dict[str, Any]:
    norm: dict[str, Any] = {
        "ok": bool(resp.get("ok", False)),
        "error_code": resp.get("error_code"),
    }
    if not norm["ok"]:
        return norm
    if op == "validate":
        norm["valid"] = resp.get("valid")
    elif op == "match":
        norm["matched"] = resp.get("matched")
    elif op == "describe":
        norm["description"] = resp.get("description")
    elif op == "parse":
        p = resp.get("parsed") or {}
        norm["parsed"] = {
            "minute": p.get("minute"),
            "hour": p.get("hour"),
            "day": p.get("day"),
            "month": p.get("month"),
            "weekday": p.get("weekday"),
            "hasSeconds": p.get("hasSeconds"),
            "minuteIsWildcard": p.get("minuteIsWildcard"),
            "hourIsWildcard": p.get("hourIsWildcard"),
            "dayIsWildcard": p.get("dayIsWildcard"),
            "monthIsWildcard": p.get("monthIsWildcard"),
            "weekdayIsWildcard": p.get("weekdayIsWildcard"),
        }
    else:
        norm["timestamps"] = resp.get("timestamps", [])
    return norm


def _run_env() -> dict[str, str]:
    env = dict(os.environ)
    ucrt_bin = Path(r"C:\msys64\ucrt64\bin")
    if ucrt_bin.exists():
        env["PATH"] = f"{ucrt_bin}{os.pathsep}{env.get('PATH', '')}"
    return env


def _run_target(name: str, cmd: list[str], payload: str) -> tuple[list[dict[str, Any]], float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=_run_env(),
        check=False,
    )
    elapsed_s = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"Target {name} exited with {proc.returncode}: {proc.stderr[:500]}")
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    return [json.loads(ln) for ln in lines], elapsed_s


def _minimize_expression(case: dict[str, Any], targets: dict[str, list[str]]) -> str:
    """Simple shrinking heuristic: try replacing tokens with '*' while keeping mismatch."""
    expr = case.get("expression", "")
    parts = expr.split()
    if len(parts) != 5:
        return expr
    cur = parts[:]
    for i in range(5):
        if cur[i] == "*":
            continue
        trial = cur[:]
        trial[i] = "*"
        trial_case = dict(case, expression=" ".join(trial))
        payload = json.dumps(trial_case) + "\n"
        norms = []
        for name, cmd in targets.items():
            res, _ = _run_target(name, cmd, payload)
            norms.append(_normalize_response(res[0], case["operation"]))
        if any(n != norms[0] for n in norms[1:]):
            cur = trial
    return " ".join(cur)


def run_differential(
    cases: list[dict[str, Any]],
    target_names: list[str],
    report_dir: Path,
    *,
    minimize: bool = True,
) -> dict[str, Any]:
    all_targets = _default_targets()
    selected = {k: all_targets[k] for k in target_names}
    payload = "".join(json.dumps(c) + "\n" for c in cases)

    outputs: dict[str, list[dict[str, Any]]] = {}
    durations: dict[str, float] = {}
    for name, cmd in selected.items():
        res, dur = _run_target(name, cmd, payload)
        if len(res) != len(cases):
            raise RuntimeError(f"Target {name} returned {len(res)} rows for {len(cases)} inputs")
        outputs[name] = res
        durations[name] = round(dur, 4)

    mismatches: list[dict[str, Any]] = []
    op_counts: Counter[str] = Counter()
    op_pass: Counter[str] = Counter()
    error_counts: Counter[str] = Counter()

    ref_name = target_names[0]
    for i, case in enumerate(cases):
        op = case["operation"]
        op_counts[op] += 1
        norm_map = {t: _normalize_response(outputs[t][i], op) for t in target_names}
        ref_norm = norm_map[ref_name]
        if not ref_norm["ok"]:
            error_counts[str(ref_norm["error_code"])] += 1
        if all(norm_map[t] == ref_norm for t in target_names[1:]):
            op_pass[op] += 1
        else:
            mismatch: dict[str, Any] = {
                "case": case,
                "outputs": norm_map,
            }
            if minimize and len(mismatches) < 20:
                mismatch["minimized_expression"] = _minimize_expression(case, selected)
            mismatches.append(mismatch)

    total = len(cases)
    passed = total - len(mismatches)
    report: dict[str, Any] = {
        "total_cases": total,
        "matched_cases": passed,
        "mismatch_cases": len(mismatches),
        "consistency_rate": round(passed / total, 6) if total else 1.0,
        "targets": target_names,
        "wall_time_seconds": durations,
        "by_operation": {
            op: {"total": op_counts[op], "matched": op_pass[op]} for op in sorted(op_counts)
        },
        "error_code_distribution": dict(sorted(error_counts.items())),
        "mismatches": mismatches[:100],
    }

    report_dir.mkdir(parents=True, exist_ok=True)
    json_path = report_dir / "differential_report.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        "# Differential Testing Report",
        "",
        f"- **Total cases:** {total}",
        f"- **Consistent across all targets:** {passed} ({report['consistency_rate']*100:.4f}%)",
        f"- **Mismatches:** {len(mismatches)}",
        f"- **Targets:** `{', '.join(target_names)}`",
        "",
        "## Wall Time (including CLI invocation & JSONL I/O)",
        "",
        "| Target | Time (s) |",
        "| --- | ---: |",
    ]
    for t, dur in durations.items():
        md_lines.append(f"| `{t}` | {dur:.4f} |")
    md_lines.extend(["", "## Breakdown by Operation", "", "| Operation | Total | Matched |", "| --- | ---: | ---: |"])
    for op, stats in report["by_operation"].items():
        md_lines.append(f"| `{op}` | {stats['total']} | {stats['matched']} |")
    if mismatches:
        md_lines.extend(["", "## Sample Mismatches", ""])
        for m in mismatches[:10]:
            md_lines.append(f"- **Case {m['case']['id']}**: `{m['case']}` -> `{m['outputs']}`")
    md_path = report_dir / "differential_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="ChronoBench cross-language differential tester")
    parser.add_argument("--count", type=int, default=10000, help="Number of cases to generate/run")
    parser.add_argument("--seed", type=int, default=20261229, help="Deterministic RNG seed")
    parser.add_argument(
        "--targets",
        nargs="+",
        default=["ts_opt", "py_opt", "cpp_opt", "ts_base", "py_base", "cpp_base"],
        help="Target implementations to compare",
    )
    parser.add_argument("--input", type=Path, default=None, help="Existing JSONL test file")
    parser.add_argument("--save-cases", type=Path, default=ROOT / "test_cases" / "differential_cases.jsonl")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports")
    parser.add_argument("--no-minimize", action="store_true")
    args = parser.parse_args()

    if args.input and args.input.exists():
        cases = [json.loads(line) for line in args.input.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        cases = generate_cases(count=args.count, seed=args.seed)
        write_jsonl(cases, args.save_cases)

    report = run_differential(cases, args.targets, args.report_dir, minimize=not args.no_minimize)
    print(
        f"Differential test: {report['matched_cases']}/{report['total_cases']} matched "
        f"({report['consistency_rate']*100:.4f}%), {report['mismatch_cases']} mismatches"
    )
    print(f"Report written to {args.report_dir / 'differential_report.json'}")
    if report["mismatch_cases"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
