# Challenge 04: Fix Leap-Year Calculation Bug

## Task
Fix the broken Gregorian leap-year logic in `starter/solution.py` (which uses only `year % 4 == 0` and mishandles century years like 1900, 2000, 2100, and 2400).

## Requirements
- Read JSONL: `{"year": 2100, "month": 2}` (1-indexed month)
- Output JSONL: `{"ok": true, "is_leap": false, "days": 28}`
