"""STARTER (buggy): unbounded dict ignoring options and LRU eviction."""
import json
import sys

store = {}
hits = 0
misses = 0

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    op = req["op"]
    if op == "set_max":
        print(json.dumps({"ok": True}))
    elif op == "access":
        k = req["expression"]  # BUG: ignores allowSeconds / allowAliases and never evicts
        if k in store:
            hits += 1
            print(json.dumps({"ok": True, "hit": True}))
        else:
            misses += 1
            store[k] = True
            print(json.dumps({"ok": True, "hit": False}))
    elif op == "stats":
        print(json.dumps({"ok": True, "size": len(store), "hits": hits, "misses": misses, "evictions": 0}))
