"""STARTER (buggy): omits century rules (100 and 400)."""
import json
import sys

DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    y = int(req["year"])
    m = int(req["month"])
    leap = (y % 4 == 0)  # BUG: 1900 and 2100 are NOT leap years!
    d = 29 if (m == 2 and leap) else DAYS[m - 1]
    print(json.dumps({"ok": True, "is_leap": leap, "days": d}))
