import json
import sys
from chronobench import CronError, parse_raw

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    try:
        p = parse_raw(req["expression"])
        print(json.dumps({"ok": True, "weekday": list(p.weekday)}))
    except CronError as exc:
        print(json.dumps({"ok": False, "error_code": exc.code}))
