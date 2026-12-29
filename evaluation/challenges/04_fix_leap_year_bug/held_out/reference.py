import json
import sys
from chronobench.bitmask import get_days_in_month, is_leap_year

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    y = int(req["year"])
    m = int(req["month"])
    print(json.dumps({"ok": True, "is_leap": is_leap_year(y), "days": get_days_in_month(y, m - 1)}))
