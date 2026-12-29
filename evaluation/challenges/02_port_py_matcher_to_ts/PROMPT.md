# Challenge 02: Port Python Date Matching Logic to TypeScript

## Task
Port the Vixie cron date-matching predicate (`matchesCron(expression, isoUtc)`) from Python into TypeScript inside `starter/solution.mjs` (or `.ts` compiled to `.mjs` — Node 20 runs `.mjs` directly).

## Requirements
- Read JSONL lines from stdin: `{"expression": "...", "timestamp": "ISO-8601-Z"}`
- Print JSONL lines to stdout: `{"ok": true, "matched": true|false}` or `{"ok": false, "error_code": "..."}`
- Implement exact Vixie OR semantics when both `day` and `weekday` are non-wildcard.
- Reject impossible day/month combinations when weekday is `*`.
- Treat `dayIsWildcard` / `weekdayIsWildcard` as `true` ONLY for literal `*` (not `1-31` or `*/1`).
