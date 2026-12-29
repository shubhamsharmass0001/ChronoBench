# Challenge 06: Fix Daylight-Saving Transition Handling

## Task
Fix the DST handling in `starter/solution.py` so that:
1. Spring-forward gaps (e.g., `2026-03-08 02:30` in `America/New_York`) advance cleanly to the first valid instant after the gap (`2026-03-08T07:30:00.000Z`).
2. Fall-back repeated hours resolve to the FIRST UTC pass (e.g., `2025-10-26 01:30` in `Europe/London` -> `2025-10-26T00:30:00.000Z`), OR to the SECOND pass when `from` is already inside the overlap window (`2026-11-01T06:00:00Z` NY -> `2026-11-01T06:30:00.000Z`).
3. Invalid timezones fail with `INVALID_TIMEZONE`.
