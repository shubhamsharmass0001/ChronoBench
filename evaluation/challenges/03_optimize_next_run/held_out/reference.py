import json
import sys
from chronobench import CronError, compile_cron
from chronobench.timezone_utils import format_utc_iso, parse_iso_timestamp

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    try:
        c = compile_cron(req["expression"])
        ms = parse_iso_timestamp(req["timestamp"])
        cnt = int(req.get("count", 1))
        vals = c.next_runs_ms(cnt, ms)
        print(json.dumps({"ok": True, "timestamps": [format_utc_iso(v) for v in vals]}))
    except CronError as exc:
        print(json.dumps({"ok": False, "error_code": exc.code}))
