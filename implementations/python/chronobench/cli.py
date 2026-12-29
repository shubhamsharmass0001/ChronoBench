"""Standardized JSONL stdin->stdout CLI for differential testing."""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from .baseline import (
    is_match_baseline_ms,
    is_valid_baseline,
    next_run_baseline_ms,
    parse_baseline,
    prev_run_baseline_ms,
)
from .compiled import DEFAULT_MAX_ITERATIONS
from .describe import describe
from .errors import CronError
from .scheduler import compile_cron, is_valid
from .timezone_utils import format_utc_iso, parse_iso_timestamp


def _handle_request(req: dict[str, Any], mode: str) -> dict[str, Any]:
    start_ns = time.perf_counter_ns()
    resp: dict[str, Any] = {
        "ok": False,
        "timestamps": [],
        "error_code": None,
        "error_message": None,
        "metadata": {"language": "python", "mode": mode, "elapsed_us": 0.0},
    }
    if "id" in req:
        resp["id"] = req["id"]

    try:
        expr = req.get("expression")
        if expr is None or not isinstance(expr, str):
            raise CronError("EMPTY_EXPRESSION", f'Invalid cron expression: "{expr}"')
        op = req.get("operation", "")
        tz = req.get("timezone")
        ts_raw = req.get("timestamp")
        count = int(req.get("count", 1))
        opts = req.get("options") or {}
        allow_seconds = bool(opts.get("allowSeconds", False))
        allow_aliases = bool(opts.get("allowAliases", False))
        max_iter = int(opts.get("maxIterations", DEFAULT_MAX_ITERATIONS))
        use_cache = bool(opts.get("useCache", True))
        is_baseline = mode == "baseline"

        if op == "validate":
            resp["ok"] = True
            resp["valid"] = (
                is_valid_baseline(expr, allow_seconds=allow_seconds, allow_aliases=allow_aliases)
                if is_baseline
                else is_valid(
                    expr,
                    allow_seconds=allow_seconds,
                    allow_aliases=allow_aliases,
                    use_cache=use_cache,
                )
            )
        elif op == "parse":
            parsed = (
                parse_baseline(expr, allow_seconds=allow_seconds, allow_aliases=allow_aliases)
                if is_baseline
                else compile_cron(
                    expr,
                    allow_seconds=allow_seconds,
                    allow_aliases=allow_aliases,
                    use_cache=use_cache,
                ).parsed
            )
            resp["ok"] = True
            resp["parsed"] = {
                "minute": list(parsed.minute),
                "hour": list(parsed.hour),
                "day": list(parsed.day),
                "month": list(parsed.month),
                "weekday": list(parsed.weekday),
                "second": list(parsed.second) if parsed.has_seconds else None,
                "hasSeconds": parsed.has_seconds,
                "minuteIsWildcard": parsed.minute_is_wildcard,
                "hourIsWildcard": parsed.hour_is_wildcard,
                "dayIsWildcard": parsed.day_is_wildcard,
                "monthIsWildcard": parsed.month_is_wildcard,
                "weekdayIsWildcard": parsed.weekday_is_wildcard,
            }
        elif op == "describe":
            resp["ok"] = True
            resp["description"] = describe(
                expr, allow_seconds=allow_seconds, allow_aliases=allow_aliases
            )
        elif op in ("match", "next", "prev", "next_n", "prev_n"):
            if ts_raw is None:
                raise CronError("INVALID_TIMESTAMP", f"{op} requires timestamp", expr)
            from_ms = parse_iso_timestamp(ts_raw)
            if is_baseline:
                if op == "match":
                    matched = is_match_baseline_ms(
                        expr,
                        from_ms,
                        tz,
                        allow_seconds=allow_seconds,
                        allow_aliases=allow_aliases,
                    )
                    resp["ok"] = True
                    resp["matched"] = matched
                elif op == "next":
                    ms = next_run_baseline_ms(
                        expr,
                        from_ms,
                        tz,
                        allow_seconds=allow_seconds,
                        allow_aliases=allow_aliases,
                        max_iterations=max_iter,
                    )
                    resp["ok"] = True
                    resp["timestamps"] = [format_utc_iso(ms)]
                elif op == "prev":
                    ms = prev_run_baseline_ms(
                        expr,
                        from_ms,
                        tz,
                        allow_seconds=allow_seconds,
                        allow_aliases=allow_aliases,
                        max_iterations=max_iter,
                    )
                    resp["ok"] = True
                    resp["timestamps"] = [format_utc_iso(ms)]
                elif op == "next_n":
                    out: list[str] = []
                    cur = from_ms
                    for _ in range(max(0, count)):
                        nxt = next_run_baseline_ms(
                            expr,
                            cur,
                            tz,
                            allow_seconds=allow_seconds,
                            allow_aliases=allow_aliases,
                            max_iterations=max_iter,
                        )
                        out.append(format_utc_iso(nxt))
                        cur = nxt
                    resp["ok"] = True
                    resp["timestamps"] = out
                elif op == "prev_n":
                    out = []
                    cur = from_ms
                    for _ in range(max(0, count)):
                        prv = prev_run_baseline_ms(
                            expr,
                            cur,
                            tz,
                            allow_seconds=allow_seconds,
                            allow_aliases=allow_aliases,
                            max_iterations=max_iter,
                        )
                        out.append(format_utc_iso(prv))
                        cur = prv
                    resp["ok"] = True
                    resp["timestamps"] = out
            else:
                compiled = compile_cron(
                    expr,
                    allow_seconds=allow_seconds,
                    allow_aliases=allow_aliases,
                    use_cache=use_cache,
                )
                if op == "match":
                    resp["ok"] = True
                    resp["matched"] = compiled.is_match_ms(from_ms, tz)
                elif op == "next":
                    ms = compiled.next_from_ms(from_ms, tz, max_iter)
                    resp["ok"] = True
                    resp["timestamps"] = [format_utc_iso(ms)]
                elif op == "prev":
                    ms = compiled.prev_from_ms(from_ms, tz, max_iter)
                    resp["ok"] = True
                    resp["timestamps"] = [format_utc_iso(ms)]
                elif op == "next_n":
                    vals = compiled.next_runs_ms(count, from_ms, tz, max_iter)
                    resp["ok"] = True
                    resp["timestamps"] = [format_utc_iso(v) for v in vals]
                elif op == "prev_n":
                    vals = compiled.prev_runs_ms(count, from_ms, tz, max_iter)
                    resp["ok"] = True
                    resp["timestamps"] = [format_utc_iso(v) for v in vals]
        else:
            raise CronError("INVALID_OPERATION", f'Unsupported operation: "{op}"', expr)
    except CronError as exc:
        resp["ok"] = False
        resp["timestamps"] = []
        resp.pop("matched", None)
        resp.pop("valid", None)
        resp["error_code"] = exc.code
        resp["error_message"] = str(exc)
    except Exception as exc:  # noqa: BLE001
        resp["error_code"] = "INTERNAL_ERROR"
        resp["error_message"] = str(exc)

    resp["metadata"]["elapsed_us"] = (time.perf_counter_ns() - start_ns) / 1000.0
    return resp


def main() -> None:
    mode = "optimized"
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--mode" and i + 1 < len(args) and args[i + 1] in ("baseline", "optimized"):
            mode = args[i + 1]

    for line in sys.stdin:
        s = line.strip()
        if not s:
            continue
        try:
            req = json.loads(s)
            out = _handle_request(req, mode)
        except Exception as exc:  # noqa: BLE001
            out = {
                "ok": False,
                "timestamps": [],
                "error_code": "INTERNAL_ERROR",
                "error_message": f"Invalid JSON input: {exc}",
                "metadata": {"language": "python", "mode": mode, "elapsed_us": 0.0},
            }
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
