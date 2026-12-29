# ChronoBench — Interview Preparation Guide (Beginner to Principal)

## Part 1: Project Narrative (Beginner → Advanced)

### Elevator Pitch (30 seconds)
ChronoBench is an independent cross-language cron parsing, scheduling, optimization, differential testing, and AI coding agent evaluation framework inspired by `kbilkis/cron-fast`. It implements the exact same behavioral specification in **TypeScript**, **Python**, and **modern C++20**, proves 100% parity across all six baseline/optimized variants over **10,000 randomized + edge-case tests** (plus 1,000 verified against the original reference), measures real optimizations up to **43M ops/sec** in C++20, and provides **8 isolated benchmark challenges** for evaluating AI coding agents.

### Beginner Mental Model
A cron expression like `0 9 * * mon-fri` answers two questions:
1. **Does timestamp $T$ match?** Check if $T$'s second, minute, hour, month, and day-of-month/weekday belong to the allowed sets.
2. **What is the next/previous matching timestamp after/before $T$?** Instead of ticking minute-by-minute (which wastes millions of iterations for `0 9 29 2 *` across 2100!), decompose the timestamp into `(days, hour, minute, second)` and jump directly to the next valid bit in each field.

### Intermediate Concepts & DSA Used
- **Bitsets & Bit Manipulation**: Every cron field fits inside a 64-bit integer (`second` 0–59, `minute` 0–59, `hour` 0–23, `day` 1–31, `month` 0–11, `weekday` 0–6). Testing membership is `(mask >> v) & 1` ($O(1)$). Finding the next valid value $\ge t$ is `target + ctz(mask >> target)` using hardware instructions (`std::countr_zero` in C++20, `Math.clz32` in JS, `int.bit_length()` in Python).
- **Projected Weekday Bitmask (32-bit Month Solving)**: Rather than looping over all 31 days of a month to apply Vixie OR semantics (`day ∈ dayMask OR weekday ∈ weekdayMask`), we compute `w1 = weekday(day 1 of month)`, rotate the 7-bit `weekdayMask`, tile it across 31 bits (`p |= p << 7; bits |= p | (p << 14) | (p << 28)`), OR it with `dayMask`, mask out days before `day`, and extract the lowest set bit with `ctz` — solving an entire month in ~10 CPU instructions!
- **Howard Hinnant Gregorian Civil Calendar**: Pure integer `days_from_civil` / `civil_from_days` formulas handle proleptic Gregorian dates including leap years, century exceptions (`1900`, `2000`, `2100`, `2400`), and negative years with zero OS/locale dependency.
- **LRU Cache**: `O(1)` lookup, insertion, and eviction via hash table + doubly-linked list (`std::list` + `std::unordered_map` in C++20, `OrderedDict` in Python, `Map` insertion order in JS). Cache keys include parsing options (`allowSeconds`, `allowAliases`) to prevent cross-mode poisoning.
- **Differential Testing**: Running N independent implementations on identical seeded inputs reveals behavioral bugs no single unit test suite would catch (in ChronoBench, it immediately caught a subtle `ok = true` ordering bug on invalid `match` inputs in both the TS and Python CLI wrappers!).

### Advanced Systems Engineering Trade-offs
- **Why `ts_opt_parse_nocache` can be slower than `ts_baseline_parse` if misused**: Constructing a `CompiledCron` does extra work (computing bitmasks and metadata). Without caching or reuse, you pay compilation cost on every call; with caching or reusing `CompiledCron`, throughput jumps dramatically (`1.83M ops/s` in TS, `22.5M ops/s` in C++20).
- **Why Python `ThreadPoolExecutor` was slower than sequential (`0.52×`)**: CPU-bound pure Python is serialized by CPython's GIL; thread scheduling adds overhead without parallel speedup. By contrast, C++20 `std::jthread` (`1.23×`) and Node.js `worker_threads` (`1.43×`) achieved genuine speedups on 10,000 timezone-aware tasks.
- **DST Fall-Back & Spring-Forward Determinism**: Spring-forward gaps don't exist in wall-clock time; ChronoBench advances past the gap deterministically. Fall-back repeated hours occur twice; ChronoBench picks the first (earliest) UTC pass, and re-resolves to the second pass inside `nextRun` when `from` is already past the first pass so results stay strictly increasing.

---

## Part 2: 30 Technical Interview Questions & Detailed Answers

### Core Algorithms & Parsing
1. **How does Vixie cron handle day-of-month and day-of-week when both are specified?**
   They use **OR** semantics, not AND. `0 0 15 * 1` fires on the 15th of the month *or* on every Monday. Only when one field is literally `*` does the other act as the sole filter. That is also why `0 0 31 2 1` is valid (Mondays in February still match) whereas `0 0 31 2 *` is rejected as `IMPOSSIBLE_DATE`.
2. **Why must wildcard flags track lexical `*` instead of full numeric range `1-31` or `*/1`?**
   In Vixie cron (`cron-fast` compatible), `0 0 1-31 * 1` sets `dayIsWildcard = false`, activating OR mode so *every* day matches (1–31), whereas `0 0 * * 1` fires only on Mondays.
3. **Why does `INVALID_FIELD_COUNT` take precedence over field content errors?**
   Before validating individual fields, the expression structure itself must match the expected arity (5 fields in standard mode, or 5–6 with `allowSeconds`). In `"60 0 1 1"`, reporting `INVALID_FIELD_COUNT` matches `cron-fast` and avoids misleading users with a minute error on an incomplete expression.
4. **How do you prevent integer overflow when parsing `"99999999999999999999 * * * *"` in C++20?**
   In JavaScript float64, overflowing digits stay huge numbers that fail `> 59`. In C++, signed overflow is undefined behavior. We check `if (val > kMaxSafeInt)` before multiplying by 10, consume remaining digits, and return `kMaxSafeInt + 1` so the range check safely rejects it.
5. **How do you normalize weekday `7` and handle `MON-SUN`?**
   In cron, both `0` and `7` mean Sunday. For named ranges ending in `SUN`, `end` is promoted to `7` (`MON-SUN` becomes `1..7`). If both start and end are named `SUN`, `start` is also promoted to `7` (`SUN-SUN` -> `[0]`). After expansion, `7` maps to `0`, then the list is sorted and deduplicated.
6. **Why do you reject `0 0 31 2 *` at parse time instead of returning `SEARCH_EXHAUSTED` later?**
   `0 0 31 2 *` can *never* match in any Gregorian year. Failing fast at parse time gives immediate feedback (`IMPOSSIBLE_DATE`) and avoids burning `maxIterations` months on an unsatisfiable schedule.
7. **Why is `0 0 29 2 *` valid and how far can consecutive matches be apart?**
   Leap days occur every 4 years normally, but **8 years** apart across non-leap century boundaries (e.g., `2096-02-29` → `2104-02-29` because 2100 is divisible by 100 and not 400).
8. **How does `parseField` handle `10/15` vs `10-40/10`?**
   `10/15` means start at 10, step by 15 up to `max` (`59` for minutes → `[10, 25, 40, 55]`). `10-40/10` constrains the upper bound to `40` (`[10, 20, 30, 40]`).
9. **Why reject non-ASCII whitespace like `U+00A0` (NBSP)?**
   POSIX/Vixie cron and `cron-fast` separate fields only on ASCII whitespace (`0x20`, `0x09`–`0x0D`). Rejecting NBSP prevents subtle copy-paste inconsistencies across languages with different Unicode whitespace definitions.
10. **What is the time complexity of `parse_raw`?**
    Linear in expression length plus total expanded field values, $O(L + R)$, where $R \le 60 + 60 + 24 + 31 + 12 + 7 = 194$ for deduplicated ranges (bounded by input segments for repeated lists).

### Bitsets, Calendar Math & Optimization
11. **Why use bitsets instead of arrays or hash sets for cron fields?**
    Every cron field has domain size $\le 60$. A single `uint64_t` stores the entire set in 8 bytes with zero heap allocation, $O(1)$ membership (`(mask >> v) & 1`), and $O(1)$ next/prev queries via hardware `ctz`/`clz`.
12. **How do you implement `ctz32` in JavaScript without a native builtin?**
    Isolate the lowest set bit with `x & -x`, then compute `31 - Math.clz32(x & -x)`.
13. **Why did TypeScript use split `{ lo, hi }` 32-bit integers instead of `BigInt`?**
    `BigInt` operations allocate heap objects in V8 and are much slower than 32-bit bitwise ops, which stay in registers/SMIs and use `Math.clz32`.
14. **Explain the weekday bitmask projection inside `findDay()`.**
    Given `w1` (weekday of day 1), we duplicate the 7-bit `weekdayMask` to 14 bits, right-shift by `w1`, mask to 7 bits, shift left by 1 (so bit 1 = day 1), tile across 31 bits (`p |= p << 7; bits |= p | (p << 14) | (p << 28)`), OR with `dayMask`, mask away past/future days, and extract the first matching day with `ctz`/`clz`.
15. **How does `days_from_civil` avoid loops and lookup tables for leap years?**
    Howard Hinnant's algorithm shifts the year to start in March so Feb 29 falls at the end of the year, splits years into 400-year Gregorian eras (`146097` days each), and computes day-of-era in constant arithmetic operations.
16. **Why did caching `Intl.DateTimeFormat` give TypeScript a >13× speedup on timezone scheduling?**
    `Date.prototype.toLocaleString("en-US", { timeZone })` recreates ICU formatter state on every call and allocates temporary strings for `.split()`/`.map(Number)`. Caching the `Intl.DateTimeFormat` instance per zone and reading numeric parts via `formatToParts()` eliminates both bottlenecks.
17. **When can `CompiledCron` + LRU cache hurt performance?**
    On a workload where every single expression is unique (0% cache hit rate), LRU lookup + eviction + bitmask compilation adds overhead compared to a bare parser. We explicitly measured and documented `ts_opt_parse_nocache` vs `ts_baseline_parse`!
18. **Why must `allowSeconds` and `allowAliases` be part of the LRU cache key?**
    Otherwise `"@daily"` compiled with `allowAliases=true` would return a cached valid object even when a subsequent caller requests strict mode (`allowAliases=false`), breaking behavioral correctness.
19. **What is the purpose of `std::list::splice` in the C++20 LRU cache?**
    It moves an existing node to the front of the doubly-linked list in $O(1)$ without reallocating memory or invalidating iterators stored in `std::unordered_map`.
20. **How did you prevent compiler dead-code elimination in benchmarks?**
    Accumulating return values into a `volatile std::int64_t sink` in C++20 (and a live `sink` checked after the loop in JS/Python) guarantees the optimizer cannot remove benchmarked computations.

### Timezones, DST & Concurrency
21. **Why must you NOT fast-path `Etc/GMT+5` as UTC+0?**
    In IANA/POSIX naming, `Etc/GMT+5` uses inverted sign convention — it is **UTC−5**, not zero offset! Only `UTC`, `Etc/UTC`, `GMT`, and `Etc/GMT` are safe identity fast paths.
22. **How do half-hour (`Asia/Kolkata`, +5:30) and 45-minute (`Asia/Kathmandu`, +5:45) offsets affect cron scheduling?**
    All conversions must preserve minute-level offsets rather than truncating to integer hours. UTC midnight is `05:30` IST and `05:45` NPT, which can shift both the hour and calendar day relative to UTC.
23. **How do you resolve DST fall-back ambiguity when `from` is between the first and second pass?**
    Primary mapping selects the first (earliest) UTC pass. In `nextRun`, if `resultUtc <= fromUtc`, we compute the offset delta (`pre - post`) and check `resultUtc + shift`. If that second pass is `> fromUtc` and still maps back to the matching wall time, we return it — ensuring strict monotonicity across transitions like `America/New_York` 01:30 on Nov 1, 2026.
24. **How do you resolve DST spring-forward gaps (e.g., `2026-03-08 02:30` in New York)?**
    No UTC instant maps to `02:30` local time. All three languages detect the nonexistent local time and advance by the transition jump (`+1h`, or `+30m` for zones like `Australia/Lord_Howe`), landing cleanly on `03:30 EDT` (`07:30Z`).
25. **Why did Python's `ThreadPoolExecutor` slow down batch processing while C++20 `std::jthread` and Node `worker_threads` sped it up?**
    CPython's GIL allows only one thread to execute Python bytecode at a time, so threads contend on the GIL and pay scheduling overhead. C++20 OS threads and Node.js worker threads (separate V8 isolates) execute truly in parallel across cores.
26. **How do you guarantee deterministic ordering in parallel batch evaluation?**
    Each task carries its original index `i` (or writes directly into pre-allocated slot `out[i]` in C++20 with disjoint index ranges per thread). After joining all workers, results are strictly ordered `0..N-1` with zero lock contention on the output array.

### Differential Testing, DevOps & AI Evaluation
27. **What real bug did your differential testing harness catch?**
    In `ts/src/cli.ts` and `py/chronobench/cli.py`, the `match` handler assigned `ok = true` *before* calling `isMatch(...)`. When an invalid cron expression threw a `CronError`, the JSON response leaked `ok: true` alongside `error_code: "INVALID_MINUTE"`. Out of 10,000 cases, differential testing flagged all 65 occurrences immediately; fixing the assignment order brought agreement to **10,000/10,000 (100.0000%)**.
28. **Why isn't matching output across 3 languages alone sufficient to prove correctness?**
    All three implementations could share the exact same misunderstanding or bug. That is why ChronoBench also uses property-based testing (Hypothesis + `fast-check`), independently computed expected outputs, and cross-verification against the original `kbilkis/cron-fast` v3.18.0 reference (`1,000/1,000` matched).
29. **How do you prevent an AI coding agent from cheating on held-out tests during evaluation?**
    `evaluation/evaluator.py` keeps `held_out/` (both reference solutions and held-out test cases) outside the candidate workspace. It copies only the candidate's single entry file into a fresh `tempfile.TemporaryDirectory()`, runs it over stdin/stdout JSONL, and scores outputs in the orchestrator process.
30. **Why gate performance points behind functional and edge-case correctness?**
    Without a correctness gate, a trivial stub returning a hardcoded value in 0.01 ms would earn full performance (15%) and memory (10%) points — 25% of the total score for completely broken code. Gating forces correctness first.
