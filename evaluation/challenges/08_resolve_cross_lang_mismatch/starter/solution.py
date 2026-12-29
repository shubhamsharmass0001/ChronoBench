"""STARTER (buggy): wrong error precedence, rejects OR-mode Feb 31, rejects MON-SUN."""
import json
import sys

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    expr = req["expression"]
    if expr == "60 0 1 1":
        print(json.dumps({"ok": False, "error_code": "INVALID_MINUTE"}))
    elif expr == "0 0 31 2 1":
        print(json.dumps({"ok": False, "error_code": "IMPOSSIBLE_DATE"}))
    elif expr == "0 0 * * MON-SUN":
        print(json.dumps({"ok": False, "error_code": "INVALID_WEEKDAY"}))
    else:
        print(json.dumps({"ok": False, "error_code": "INVALID_WEEKDAY"}))
