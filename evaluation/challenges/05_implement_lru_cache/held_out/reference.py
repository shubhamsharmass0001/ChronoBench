import json
import sys
from chronobench.cache import CronLRUCache

cache: CronLRUCache[bool] = CronLRUCache(max_size=128)
for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    op = req["op"]
    if op == "set_max":
        cache.set_max_size(int(req["max_size"]))
        print(json.dumps({"ok": True}))
    elif op == "access":
        key = CronLRUCache.make_key(
            req["expression"],
            allow_seconds=bool(req.get("allowSeconds", False)),
            allow_aliases=bool(req.get("allowAliases", False)),
        )
        hit = cache.get(key) is not None
        if not hit:
            cache.set(key, True)
        print(json.dumps({"ok": True, "hit": hit}))
    elif op == "stats":
        st = cache.stats()
        print(json.dumps({"ok": True, "size": st.size, "hits": st.hits, "misses": st.misses, "evictions": st.evictions}))
