# Challenge 05: Implement Bounded Option-Aware LRU Expression Cache

## Task
Implement a bounded LRU cache in `starter/solution.py` that keys entries by `(expression, allowSeconds, allowAliases)` and tracks `size`, `hits`, `misses`, and `evictions`.

## Requirements
- Read JSONL commands: `{"op": "set_max", "max_size": N}`, `{"op": "access", "expression": "...", "allowSeconds": bool, "allowAliases": bool}`, `{"op": "stats"}`
- Output JSONL responses for each command (`{"ok": true, "hit": bool}` for `access`, `{"ok": true, "size": ..., "hits": ..., "misses": ..., "evictions": ...}` for `stats`, `{"ok": true}` for `set_max`).
