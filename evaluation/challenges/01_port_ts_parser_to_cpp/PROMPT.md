# Challenge 01: Port TypeScript Cron Field Parser to C++20

## Task
Port the 5-field cron expression parser (`parse_field` / `parse_cron`) from TypeScript rules (matching `SPECIFICATION.md`) into modern C++20 inside `starter/solution.cpp`.

## Requirements
- Read JSON lines from stdin: `{"expression": "..."}`
- Print JSON lines to stdout: `{"ok": true, "minute": [...], "hour": [...], "day": [...], "month": [...], "weekday": [...]}` or `{"ok": false, "error_code": "..."}`
- Months are 0-indexed (`0–11`), weekdays are normalized (`7 -> 0`), sorted & deduplicated.
- Enforce field bounds, step > 0, no trailing/leading/double commas, `MON-SUN` promotion, and impossible day/month rejection when weekday is `*`.
- Enforce `INVALID_FIELD_COUNT` before content errors.

## Constraints
- C++20 standard library only (no external packages).
- Time limit: 5 seconds per test batch. Memory limit: 256 MB.
