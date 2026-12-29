# ChronoBench Behavioral Specification

**Version:** 1.0.0  
**Reference:** [`kbilkis/cron-fast`](https://github.com/kbilkis/cron-fast) v3.18.0 (MIT License)

This document defines the exact, shared behavioral contract implemented across **TypeScript**, **Python**, and **C++20** in ChronoBench. It strictly separates **Core Reference Compatibility (5-field Vixie-style cron matching `cron-fast`)** from **Documented ChronoBench Extensions**.

---

## 1. Core Reference Compatibility Behavior (`cron-fast` v3.18.0)

### 1.1 Expression Structure

Standard 5-field cron expressions separated by ASCII whitespace (`0x20`, `0x09`–`0x0D`):

```text
<minute> <hour> <day-of-month> <month> <day-of-week>
```

- Leading and trailing ASCII whitespace is ignored.
- Non-ASCII whitespace (e.g., NBSP `U+00A0`) is **not** a valid separator and MUST be rejected.
- Empty or whitespace-only expressions fail with `EMPTY_EXPRESSION`.
- Expressions whose field count is not 5 (unless extensions are enabled) fail with `INVALID_FIELD_COUNT`.
- **Error precedence**: `EMPTY_EXPRESSION` and `INVALID_FIELD_COUNT` MUST fire before per-field content errors (e.g. `"60 0 1 1"` fails with `INVALID_FIELD_COUNT`, not `INVALID_MINUTE`).

### 1.2 Field Bounds & Normalization

| Field | Range (input) | Internal / Output Range | Named Tokens (case-insensitive, 3-letter only) |
| --- | --- | --- | --- |
| `second` *(extension)* | `0–59` | `0–59` | None |
| `minute` | `0–59` | `0–59` | None |
| `hour` | `0–23` | `0–23` | None |
| `day` (day-of-month) | `1–31` | `1–31` | None |
| `month` | `1–12` | `0–11` (`0=Jan, 11=Dec`) | `JAN`–`DEC` |
| `weekday` (day-of-week) | `0–7` | `0–6` (`0=Sun, 6=Sat`, `7 -> 0`) | `SUN`–`SAT` |

- Leading zeros on numeric tokens (e.g., `007`, `000`, `059`) are valid.
- Full names (`JANUARY`, `MONDAY`), partial names (`JANU`, `MOND`), signs (`+5`, `-1`), decimals (`1.5`), trailing junk (`5x`, `5*`, `5e2`), and cross-field names (`MON` in month, `JAN` in weekday) are rejected.
- Very large numeric tokens MUST NOT overflow silently (reject as out-of-range in all languages, with explicit overflow guards in C++20).
- Parsed value lists are strictly sorted ascending and deduplicated.

### 1.3 Supported Field Syntax

Each field is a comma-separated list of segments (empty segments, leading commas, trailing commas are invalid):

| Form | Meaning | Notes |
| --- | --- | --- |
| `*` | Full field range `[min, max]` | Sets `<field>IsWildcard = true` **only** when the entire field token is literally `*` (not `*/1`, `0-59`, `*,5`). |
| `a` | Single value `a` | `min <= a <= max`. |
| `a-b` | Inclusive range `[a, b]` | Requires `min <= a <= b <= max`. No multiple dashes (`1-5-10`). |
| `*/s` | `[min, max]` stepped by `s` | `s > 0`. |
| `a-b/s` | `[a, b]` stepped by `s` | `s > 0`, `min <= a <= b <= max`. |
| `a/s` | `[a, max]` stepped by `s` | `s > 0`, `min <= a <= max`. |
| `*,a` | Bare `*` inside list expands to `[min, max]` | `wildcard` flag remains `false`. |

Special weekday rules (matching `cron-fast` v3.18.0):
- Both `0` and `7` represent Sunday and normalize to `0` (deduplicated, sorted ascending).
- In a range `a-b`, if `b` is a named `SUN`, `end` is promoted to `7` so `MON-SUN` (1–7) and `SAT-SUN` (6–7) are valid.
- If `a` is a named `SUN` and `b` is also a named `SUN`, `start` is promoted to `7` (`SUN-SUN` -> `[0]`). Otherwise `SUN-MON` stays `0-1` -> `[0, 1]`.
- Reversed numeric or non-SUN name ranges (`6-0`, `7-1`, `FRI-TUE`, `tue-mon`) are rejected.
- Step values may resolve via the field's name table when present (e.g., `*/MAR` -> step 3, `*/SUN` -> step 0 -> rejected, `*/FOO` -> rejected).

### 1.4 Day-of-Month & Day-of-Week Semantics (Vixie OR Rule)

- If `dayIsWildcard && weekdayIsWildcard`: every day matches.
- If `dayIsWildcard && !weekdayIsWildcard`: day matches iff `weekday` is in `weekdaySet`.
- If `!dayIsWildcard && weekdayIsWildcard`: day matches iff `day` is in `daySet`.
- If `!dayIsWildcard && !weekdayIsWildcard`: day matches iff `day` is in `daySet` **OR** `weekday` is in `weekdaySet`.

### 1.5 Impossible Day/Month Validation

- When `dayIsWildcard == false`, `month.length < 12`, and `weekdayIsWildcard == true`, verify that at least one `(day, month)` pair exists in the proleptic Gregorian calendar (allowing Feb 29 for leap years).
- Examples rejected with `IMPOSSIBLE_DATE`: `0 0 31 2 *`, `0 0 30 2 *`, `0 0 31 4 *`, `0 0 31 2,4,6,9,11 *`.
- Examples accepted: `0 0 29 2 *` (exists in leap years), `0 0 31 2 1` (OR semantics with restricted weekday: fires on Mondays in February), `0 0 30-31 2,4 *` (Apr 30 exists).

### 1.6 Timestamp Inclusivity, Precision & Output Format

- All input timestamps are normalized to UTC epoch milliseconds/seconds.
- All output timestamps are UTC instants formatted as ISO 8601 `YYYY-MM-DDTHH:MM:SS.000Z` (milliseconds `.000Z` in standard 5-field mode; exact second in 6-field mode).
- **`nextRun` (5-field)**: strictly **after** `from`. Starts searching at `floor_minute(wall(from)) + 1 minute` (zero seconds/ms).
- **`previousRun` (5-field)**: strictly **before** `from`. If `from` is exactly on a minute boundary (`fromMs % 60000 == 0`), starts at `floor_minute(wall(from)) - 1 minute`; otherwise starts at `floor_minute(wall(from))` (so at `09:00:30`, `09:00:00` is the previous run).
- **`nextRun` (6-field extension)**: starts at `floor_second(wall(from)) + 1 second`.
- **`previousRun` (6-field extension)**: if `fromMs % 1000 == 0`, starts at `floor_second(wall(from)) - 1 second`; otherwise `floor_second(wall(from))`.
- **`nextRuns(count)` / `previousRuns(count)`**: returns `[]` when `count <= 0`; otherwise returns up to `count` strictly increasing (`nextRuns`) or strictly decreasing (`previousRuns`) timestamps.
- **`isMatch(date)`**: checks whether the wall-clock components of `date` in `timezone` (default UTC) match every field mask (and the day/weekday rule). Note: in 5-field mode, seconds/ms are ignored by `isMatch` (matching `cron-fast`); in 6-field mode, seconds are checked.

### 1.7 Timezone & DST Policy

ChronoBench delegates all timezone rules to the platform/standard IANA tzdata (`Intl.DateTimeFormat` in TS, `zoneinfo` in Python, `std::chrono::locate_zone` in C++20). No manual timezone database is implemented.

Zero-offset aliases (`UTC`, `Etc/UTC`, `GMT`, `Etc/GMT`) use an identity fast path. Non-zero POSIX-inverted zones like `Etc/GMT+5` (UTC-5) MUST go through the IANA tzdata.

Invalid or empty/whitespace-only timezones fail with `INVALID_TIMEZONE`.

#### DST Spring-Forward (Non-existent Wall Time / Gap)
When a scheduled wall time falls inside a DST gap (e.g., `2026-03-08 02:30` in `America/New_York`):
- ChronoBench resolves the nonexistent local time to the **first valid instant after the gap** by advancing by the gap offset (`wall + 1h` converted back, matching `cron-fast`'s gap handling). Wait: in differential testing, if `wall` is in a gap, we must ensure TS, Python, and C++20 agree identically!
- Deterministic rule: find the exact local-to-UTC mapping via `choose_earliest` / iterative convergence; if no exact instant produces `targetWall`, shift `targetWall` forward by the transition gap (`+3600s`, or `post_offset - pre_offset`) so the run executes cleanly right after the clock jumps forward.

#### DST Fall-Back (Repeated / Ambiguous Wall Time)
When a wall time occurs twice (e.g., `2025-10-26 01:30` in `Europe/London`, occurring at `00:30Z` BST and `01:30Z` GMT):
- **Primary rule**: Always resolve an ambiguous wall time to its **FIRST (earliest) UTC occurrence** (`00:30Z`).
- **Strictly-after guard in `nextRun`**: If the first UTC occurrence is `<= from` (meaning `from` is already inside the transition window between the first and second pass, e.g., `from = 2026-11-01T06:00:00Z` = `01:00 EST` and target is `01:30`), re-resolve to the **second (later) UTC occurrence** (`06:30Z`), provided it is `> from` and maps back to the matching wall time.
- **Strictly-before guard in `previousRun`**: If the first pass is `>= from`, check that returned runs are strictly `< from`.

### 1.8 Search Limits & Exhaustion

- Default search limit matches `cron-fast`: `maxIterations = 1000` **months** (~83.3 years) for day/month search, or a caller-configured `maxIterations` / `maxYears`.
- If no matching timestamp is found within the limit, fail with `SEARCH_EXHAUSTED`.
- For example, `0 0 29 2 1` (Feb 29 on a Monday) occurs every 28 years (~336 months), well within 1000 months; century gaps like `2096 -> 2104` (8 years = 96 months) are also handled cleanly.
- Setting `maxIterations` to a tiny number (e.g., `1`) deterministically triggers `SEARCH_EXHAUSTED`.

### 1.9 Standardized Error Codes (JSONL Differential Interface)

| Error Code | Trigger |
| --- | --- |
| `EMPTY_EXPRESSION` | Empty or ASCII-whitespace-only expression |
| `INVALID_FIELD_COUNT` | Wrong number of whitespace-separated fields |
| `INVALID_SECOND` | Invalid second field (6-field extension) |
| `INVALID_MINUTE` | Invalid minute field |
| `INVALID_HOUR` | Invalid hour field |
| `INVALID_DAY` | Invalid day-of-month field |
| `INVALID_MONTH` | Invalid month field |
| `INVALID_WEEKDAY` | Invalid day-of-week field |
| `IMPOSSIBLE_DATE` | Day/month pair never occurs and weekday is `*` |
| `INVALID_TIMEZONE` | Unknown, empty, or whitespace-only IANA timezone |
| `INVALID_TIMESTAMP` | Malformed ISO 8601 reference/match timestamp |
| `INVALID_ALIAS` | Unknown `@alias` (when extensions enabled) |
| `SEARCH_EXHAUSTED` | No match within configured `maxIterations` |
| `INVALID_OPERATION` | Unsupported CLI/JSONL operation |
| `INTERNAL_ERROR` | Unexpected failure |

---

## 2. Documented ChronoBench Extensions

All extensions are opt-in via options (`allowSeconds`, `allowAliases`, `maxIterations`, `cacheSize`) so default mode matches `cron-fast` v3.18.0 strictly.

### 2.1 Optional 6-Field Expressions (Seconds)
When `allowSeconds: true`:
- Accepts `<second> <minute> <hour> <day> <month> <weekday>` (6 fields) in addition to 5 fields.
- In 5-field expressions with `allowSeconds: true`, `second` defaults to `{0}` (`secondIsWildcard = false`, matching minute-aligned cron semantics).
- In 6-field expressions, `second` is parsed with range `0–59` and `secondBitmask` is a `uint64_t`.

### 2.2 Common Scheduling Aliases
When `allowAliases: true`:

| Alias | Equivalent Expression |
| --- | --- |
| `@yearly`, `@annually` | `0 0 1 1 *` |
| `@monthly` | `0 0 1 * *` |
| `@weekly` | `0 0 * * 0` |
| `@daily`, `@midnight` | `0 0 * * *` |
| `@hourly` | `0 * * * *` |
| `@every_minute` | `* * * * *` |
| `@every_second` *(requires `allowSeconds: true`)* | `* * * * * *` |

Aliases are matched case-insensitively after trimming ASCII whitespace.

### 2.3 Additional API Capabilities
- `previousRuns(expression, count, options)` — Previous N execution times, strictly decreasing.
- `compile(expression, options)` / `CompiledCron` — Parse once into immutable bitmasks; reuse across repeated schedule/match calls.
- `CronCache` (LRU expression cache) — Configurable `maxSize`, option-aware cache keys (`expr|allowSeconds|allowAliases`), hit/miss/eviction telemetry.
- `batchEvaluate(...)` — Deterministic ordered batch evaluation with sequential and parallel execution modes.
- `describe(expression)` — Human-readable English description matching `cron-fast`.

---

## 3. Known Limitations & Improvements Over `cron-fast` v3.18.0

| Area | `cron-fast` v3.18.0 | ChronoBench Improvement |
| --- | --- | --- |
| Field matching | `Array.includes()` linear scans | O(1) bitmask checks (`uint64_t` in C++20, `int` in Python, split 32-bit ints in TS) |
| Timezone conversion | New `Intl.DateTimeFormat` / `toLocaleString` + string split per call | Cached formatter/zone objects + fast numeric extraction + UTC identity path |
| Expression reuse | Re-parses string on every `nextRun` / `isMatch` | `CompiledCron` + thread-safe/option-keyed LRU cache with hit/miss metrics |
| Day search | `toMask()` recomputed on every call, fixed 1000-month cap | Precomputed bitmasks at parse time, configurable `maxIterations`, hardware `clz`/`ctz` |
| Seconds & aliases | 5-field only, no aliases | Opt-in 6-field seconds & `@alias` extensions |
| Batch processing | None | Sequential & parallel batch APIs preserving deterministic ordering |
| Numeric overflow | Implicit JS float64 behavior | Explicit overflow guards across all 3 languages (safe in C++20) |
| Previous N runs | Single `previousRun` only | Native `previousRuns(count)` |
| Cross-language verification | Single language (TS) | Standardized JSONL differential testing harness across TS, Python, C++20 |
