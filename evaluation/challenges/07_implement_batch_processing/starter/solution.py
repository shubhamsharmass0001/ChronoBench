"""STARTER (buggy): drops invalid items and breaks index order."""
import json
import sys

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    # BUG: always fails with INTERNAL_ERROR
    print(json.dumps({"ok": False, "error_code": "INTERNAL_ERROR"}))
