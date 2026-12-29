"""Cross-verify ChronoBench implementations against the original kbilkis/cron-fast reference."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF_REPO = Path(r"C:\Users\user\.gemini\antigravity\brain\67df5e69-c3a7-4ea4-81d8-eee99895e0e2\scratch\cron-fast")


def _build_ref_driver() -> str:
    src_url = (REF_REPO / "src" / "index.ts").resolve().as_uri()
    return f"""
import readline from "node:readline";
import {{ nextRun, previousRun, nextRuns, isMatch, isValid, describe }} from "{src_url}";
const rl = readline.createInterface({{ input: process.stdin, crlfDelay: Infinity }});
rl.on("line", (line) => {{
  const t = line.trim();
  if (!t) return;
  const req = JSON.parse(t);
  try {{
    const opts = {{}};
    if (req.timestamp) opts.from = new Date(req.timestamp);
    if (req.timezone !== null && req.timezone !== undefined) opts.timezone = req.timezone;
    let out = {{ ok: true, timestamps: [] }};
    if (req.operation === "validate") out.valid = isValid(req.expression);
    else if (req.operation === "describe") out.description = describe(req.expression);
    else if (req.operation === "match") out.matched = isMatch(req.expression, new Date(req.timestamp), req.timezone ? {{ timezone: req.timezone }} : undefined);
    else if (req.operation === "next") out.timestamps = [nextRun(req.expression, opts).toISOString()];
    else if (req.operation === "prev") out.timestamps = [previousRun(req.expression, opts).toISOString()];
    else if (req.operation === "next_n") out.timestamps = nextRuns(req.expression, req.count || 1, opts).map(d => d.toISOString());
    console.log(JSON.stringify(out));
  }} catch (e) {{
    console.log(JSON.stringify({{ ok: false, timestamps: [], error: String(e) }}));
  }}
}});
"""


def main() -> None:
    if not (REF_REPO / "src" / "index.ts").exists():
        print(f"Reference repo not found at {REF_REPO}; skipping reference cross-check.")
        return

    cases_path = ROOT / "test_cases" / "differential_cases.jsonl"
    raw_cases = [json.loads(ln) for ln in cases_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    # Filter to operations & 5-field standard mode supported by cron-fast
    ref_cases = [
        c for c in raw_cases
        if c["operation"] in ("validate", "describe", "match", "next", "prev", "next_n")
        and not (c.get("options") or {}).get("allowSeconds")
        and not (c.get("options") or {}).get("allowAliases")
        and not (c.get("options") or {}).get("maxIterations")
        and (c.get("timezone") not in ("", "   "))
    ][:1000]

    payload = "".join(json.dumps(c) + "\n" for c in ref_cases)
    tsx_bin = str(ROOT / "implementations" / "typescript" / "node_modules" / ".bin" / "tsx.cmd")
    driver = _build_ref_driver()
    driver_path = ROOT / "differential_testing" / "_ref_driver.mts"
    driver_path.write_text(driver, encoding="utf-8")
    try:
        ref_proc = subprocess.run([tsx_bin, str(driver_path)], input=payload, capture_output=True, text=True, encoding="utf-8", check=True)
    finally:
        driver_path.unlink(missing_ok=True)
    ref_rows = [json.loads(ln) for ln in ref_proc.stdout.splitlines() if ln.strip()]

    ts_cli = str(ROOT / "implementations" / "typescript" / "dist" / "cli.js")
    cb_proc = subprocess.run(["node", ts_cli, "--mode", "optimized"], input=payload, capture_output=True, text=True, encoding="utf-8", check=True)
    cb_rows = [json.loads(ln) for ln in cb_proc.stdout.splitlines() if ln.strip()]

    matched = 0
    mismatches = []
    for c, r, b in zip(ref_cases, ref_rows, cb_rows):
        same_ok = bool(r["ok"]) == bool(b["ok"])
        op = c["operation"]
        same_val = True
        if same_ok and r["ok"]:
            if op == "validate":
                same_val = r.get("valid") == b.get("valid")
            elif op == "describe":
                same_val = r.get("description") == b.get("description")
            elif op == "match":
                same_val = r.get("matched") == b.get("matched")
            else:
                same_val = r.get("timestamps") == b.get("timestamps")
        if same_ok and same_val:
            matched += 1
        else:
            mismatches.append({"case": c, "cron_fast": r, "chronobench_ts": b})

    report = {
        "total_cases": len(ref_cases),
        "matched_cases": matched,
        "mismatch_cases": len(mismatches),
        "agreement_rate": round(matched / len(ref_cases), 6) if ref_cases else 1.0,
        "sample_mismatches": mismatches[:20],
    }
    out_path = ROOT / "reports" / "reference_comparison.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"vs cron-fast reference: {matched}/{len(ref_cases)} matched ({report['agreement_rate']*100:.2f}%), {len(mismatches)} diffs")


if __name__ == "__main__":
    main()
