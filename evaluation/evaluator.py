"""Isolated automated evaluator for ChronoBench AI coding agent challenges.

Enforces:
- Strict candidate workspace isolation (held-out tests & reference solutions are never copied).
- Weighted rubric: Functional 50%, Edge cases 20%, Performance 15%, Memory 10%, Regression 5%.
- Correctness gate: Performance & memory points require 100% pass on functional + edge cases.
- Manual AI solution support without any paid API dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parent.parent
CHALLENGES_DIR = ROOT / "evaluation" / "challenges"


def _run_env() -> dict[str, str]:
    env = dict(os.environ)
    ucrt = Path(r"C:\msys64\ucrt64\bin")
    if ucrt.exists():
        env["PATH"] = f"{ucrt}{os.pathsep}{env.get('PATH', '')}"
    env["CHRONOBENCH_TS_DIST_URL"] = (ROOT / "implementations" / "typescript" / "dist" / "index.js").resolve().as_uri()
    return env


def _match_expected(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    if actual.get("ok") != expected.get("ok"):
        return False
    if not expected.get("ok"):
        return actual.get("error_code") == expected.get("error_code")
    for k, v in expected.items():
        if k == "ok":
            continue
        if k == "results" and isinstance(v, list) and isinstance(actual.get("results"), list):
            if len(v) != len(actual["results"]):
                return False
            for er, ar in zip(v, actual["results"]):
                for rk, rv in er.items():
                    if ar.get(rk) != rv:
                        return False
        elif actual.get(k) != v:
            return False
    return True


def _prepare_command(
    challenge_dir: Path,
    meta: dict[str, Any],
    candidate_dir: Path,
    workdir: Path,
    *,
    is_reference: bool,
) -> list[str]:
    lang = meta["language"]
    entry = meta["entry"]
    if is_reference:
        src = challenge_dir / "held_out" / entry.replace("solution.", "reference.")
    else:
        src = candidate_dir / entry
    if not src.exists():
        raise FileNotFoundError(f"Entry file not found: {src}")

    dst = workdir / src.name
    shutil.copy2(src, dst)

    if lang == "python":
        return [sys.executable, str(dst)]
    if lang == "node":
        return ["node", str(dst)]
    if lang == "cpp":
        out_bin = workdir / ("solution.exe" if os.name == "nt" else "solution")
        cpp_root = ROOT / "implementations" / "cpp"
        ucrt_gpp = Path(r"C:\msys64\ucrt64\bin\g++.exe")
        gpp = os.environ.get("CHRONOBENCH_CXX") or (str(ucrt_gpp) if ucrt_gpp.exists() else "g++")
        cmd = [gpp, "-std=c++20", "-O2", str(dst), "-o", str(out_bin)]
        if is_reference:
            cmd.extend(["-I", str(cpp_root / "include"), str(cpp_root / "src" / "cron.cpp"), "-pthread"])
        comp = subprocess.run(cmd, capture_output=True, text=True, env=_run_env(), check=False)
        if comp.returncode != 0:
            raise RuntimeError(f"C++ compile failed: {comp.stderr[:600]}")
        return [str(out_bin)]
    raise ValueError(f"Unsupported language: {lang}")


def _exec_with_metrics(cmd: list[str], payload: str, timeout_s: float) -> tuple[list[dict[str, Any]], float, float]:
    t0 = time.perf_counter()
    peak_rss_mb = 0.0
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=_run_env(),
    )
    try:
        ps = psutil.Process(proc.pid)
        try:
            peak_rss_mb = max(peak_rss_mb, ps.memory_info().rss / (1024 * 1024))
        except psutil.Error:
            pass
    except psutil.Error:
        ps = None

    stdout, stderr = proc.communicate(input=payload, timeout=timeout_s)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if proc.returncode != 0:
        raise RuntimeError(f"Exit {proc.returncode}: {stderr[:400]}")
    rows = [json.loads(ln) for ln in stdout.splitlines() if ln.strip()]
    return rows, elapsed_ms, peak_rss_mb


def evaluate_challenge(
    challenge_dir: Path,
    candidate_dir: Path,
    *,
    is_reference: bool = False,
) -> dict[str, Any]:
    meta = json.loads((challenge_dir / "grading.json").read_text(encoding="utf-8"))
    public_tests = json.loads((challenge_dir / "public_tests.json").read_text(encoding="utf-8"))
    held_out_tests = json.loads((challenge_dir / "held_out" / "tests.json").read_text(encoding="utf-8"))
    all_tests = public_tests + held_out_tests

    # Isolated temporary workspace — NEVER contains held_out/tests.json or reference code
    with tempfile.TemporaryDirectory(prefix="chronobench_eval_") as tmp:
        workdir = Path(tmp)
        try:
            cmd = _prepare_command(challenge_dir, meta, candidate_dir, workdir, is_reference=is_reference)
            payload = "".join(json.dumps(t["input"]) + "\n" for t in all_tests)
            actual_rows, elapsed_ms, peak_mem_mb = _exec_with_metrics(
                cmd, payload, float(meta.get("timeout_seconds", 10))
            )
        except Exception as exc:
            return {
                "challenge": meta["id"],
                "target": "reference" if is_reference else candidate_dir.name,
                "passed": 0,
                "failed": len(all_tests),
                "total": len(all_tests),
                "execution_ms": 0.0,
                "peak_memory_mb": 0.0,
                "failure_categories": ["runtime_or_compile_error"],
                "error": str(exc),
                "score": 0.0,
                "score_breakdown": {"functional": 0.0, "edge_cases": 0.0, "performance": 0.0, "memory": 0.0, "regression": 0.0},
                "diffs": [],
            }

    cat_total = {"functional": 0, "edge_cases": 0, "regression": 0}
    cat_pass = {"functional": 0, "edge_cases": 0, "regression": 0}
    diffs = []
    fail_cats = set()

    for idx, t in enumerate(all_tests):
        cat = t.get("category", "functional")
        cat_total[cat] = cat_total.get(cat, 0) + 1
        actual = actual_rows[idx] if idx < len(actual_rows) else {"ok": False, "error_code": "MISSING_OUTPUT"}
        if _match_expected(actual, t["expected"]):
            cat_pass[cat] = cat_pass.get(cat, 0) + 1
        else:
            fail_cats.add(cat)
            diffs.append({"index": idx, "category": cat, "input": t["input"], "expected": t["expected"], "actual": actual})

    def ratio(c: str) -> float:
        return 1.0 if cat_total.get(c, 0) == 0 else cat_pass.get(c, 0) / cat_total[c]

    func_r = ratio("functional")
    edge_r = ratio("edge_cases")
    reg_r = ratio("regression")
    correctness_gate = (func_r == 1.0 and edge_r == 1.0)

    w = meta["weights"]
    func_pts = func_r * w["functional"] * 100.0
    edge_pts = edge_r * w["edge_cases"] * 100.0
    reg_pts = reg_r * w["regression"] * 100.0

    perf_pts = 0.0
    mem_pts = 0.0
    if correctness_gate:
        target_ms = float(meta.get("target_ms", 100.0))
        perf_pts = (1.0 if elapsed_ms <= target_ms else max(0.0, target_ms / elapsed_ms)) * w["performance"] * 100.0
        target_mem = float(meta.get("target_mem_mb", 64.0))
        mem_pts = (1.0 if peak_mem_mb <= target_mem else max(0.0, target_mem / max(peak_mem_mb, 1.0))) * w["memory"] * 100.0

    total_score = round(func_pts + edge_pts + perf_pts + mem_pts + reg_pts, 2)
    passed = sum(cat_pass.values())
    total = len(all_tests)

    return {
        "challenge": meta["id"],
        "target": "reference" if is_reference else candidate_dir.name,
        "passed": passed,
        "failed": total - passed,
        "total": total,
        "execution_ms": round(elapsed_ms, 2),
        "peak_memory_mb": round(peak_mem_mb, 2),
        "failure_categories": sorted(fail_cats),
        "score": total_score,
        "score_breakdown": {
            "functional": round(func_pts, 2),
            "edge_cases": round(edge_pts, 2),
            "performance": round(perf_pts, 2),
            "memory": round(mem_pts, 2),
            "regression": round(reg_pts, 2),
        },
        "diffs": diffs[:10],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="ChronoBench AI coding agent evaluator")
    parser.add_argument("--challenge", type=str, default=None, help="Single challenge ID")
    parser.add_argument("--candidate", type=Path, default=None, help="Path to manually supplied AI candidate directory")
    parser.add_argument("--mode", choices=["calibrate", "reference", "starter", "candidate"], default="calibrate")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "evaluation_report.json")
    args = parser.parse_args()

    challenge_dirs = sorted(p for p in CHALLENGES_DIR.iterdir() if p.is_dir())
    if args.challenge:
        challenge_dirs = [p for p in challenge_dirs if p.name == args.challenge]
        if not challenge_dirs:
            raise SystemExit(f"Challenge not found: {args.challenge}")

    results: list[dict[str, Any]] = []
    for cdir in challenge_dirs:
        if args.mode == "calibrate":
            results.append(evaluate_challenge(cdir, cdir / "starter", is_reference=False))
            results.append(evaluate_challenge(cdir, cdir / "held_out", is_reference=True))
        elif args.mode == "starter":
            results.append(evaluate_challenge(cdir, cdir / "starter", is_reference=False))
        elif args.mode == "reference":
            results.append(evaluate_challenge(cdir, cdir / "held_out", is_reference=True))
        else:
            if not args.candidate:
                raise SystemExit("--candidate is required when --mode candidate")
            results.append(evaluate_challenge(cdir, args.candidate, is_reference=False))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")

    print(f"{'Challenge':<34} {'Target':<10} {'Pass':<7} {'Time(ms)':>9} {'Mem(MB)':>8} {'Score':>7}")
    print("-" * 80)
    for r in results:
        print(
            f"{r['challenge']:<34} {r['target']:<10} {r['passed']}/{r['total']:<4} "
            f"{r['execution_ms']:>9.2f} {r['peak_memory_mb']:>8.2f} {r['score']:>7.2f}"
        )

    if args.mode == "calibrate":
        bad = [
            r for r in results
            if (r["target"] == "reference" and r["score"] < 90.0)
            or (r["target"] == "starter" and r["failed"] == 0)
        ]
        if bad:
            print("CALIBRATION FAILED:", bad)
            sys.exit(1)
        print("\nCalibration OK: every starter fails meaningfully and every reference scores >= 90/100.")


if __name__ == "__main__":
    main()
