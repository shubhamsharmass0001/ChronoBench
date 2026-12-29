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
        res = c.next_from_ms(ms, req.get("timezone"))
        print(json.dumps({"ok": True, "timestamps": [format_utc_iso(res)]}))
    except CronError as exc:
        print(json.dumps({"ok": False, "error_code": exc.code}))
