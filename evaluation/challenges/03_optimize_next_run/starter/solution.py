"""STARTER (deliberately slow & capped too tightly): minute-by-minute loop."""
import json
import sys
from datetime import datetime, timedelta, timezone


def naive_next(expr: str, ts: str) -> str:
    # Intentionally naive and fails on sparse/multi-year jumps
    m, h, d, mo, wd = expr.split()
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(10000):  # times out / gives up after ~7 days
        if (m == "*" or dt.minute == int(m)) and (h == "*" or dt.hour == int(h)):
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        dt += timedelta(minutes=1)
    raise RuntimeError("SEARCH_EXHAUSTED")


for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    try:
        print(json.dumps({"ok": True, "timestamps": [naive_next(req["expression"], req["timestamp"])]}))
    except Exception:
        print(json.dumps({"ok": False, "error_code": "SEARCH_EXHAUSTED"}))
