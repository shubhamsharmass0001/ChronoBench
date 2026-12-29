"""STARTER (buggy): ignores DST gaps, fall-back ambiguity, and timezone offsets."""
import json
import sys
from datetime import datetime, timezone

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    # BUG: returns input timestamp unchanged instead of computing timezone-aware next run
    print(json.dumps({"ok": True, "timestamps": [req["timestamp"]]}))
