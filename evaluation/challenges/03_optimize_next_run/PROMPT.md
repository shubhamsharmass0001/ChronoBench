# Challenge 03: Optimize Slow Next-Run Calculation

## Task
Replace the naive minute-by-minute next-run search in `starter/solution.py` with a bitset/jump-based implementation that jumps directly to the next valid hour, day, month, and year.

## Requirements
- Read JSONL lines: `{"expression": "...", "timestamp": "ISO-8601-Z", "count": N}`
- Write JSONL lines: `{"ok": true, "timestamps": ["...Z", ...]}`
- Must handle sparse schedules (e.g., `0 9 29 2 *` across non-leap century 2100) within milliseconds.
- Performance points are awarded ONLY when all functional & edge-case tests pass.
