# ChronoBench Optimizations Analysis

Every optimization below was measured against an honest, functionally identical baseline in all three languages (plus the original `kbilkis/cron-fast` v3.18.0 reference). Negative or neutral findings are documented explicitly alongside wins.

## 1. Bitset-Based Parsing & Hardware Bit-Scan Scheduling
- **Change**: Precompile allowed field values into compact bitmasks (`uint64_t` / `uint32_t` in C++20, arbitrary-precision `int` in Python, split unsigned 32-bit `{ lo, hi }` in TypeScript). Replace `Array.includes()` / linear loops with O(1) bit checks and hardware bit-scan instructions (`std::countr_zero` / `std::countl_zero`, `Math.clz32`, `int.bit_length()`).
- **Weekday Projection**: Instead of looping over 28–31 days to evaluate Vixie OR semantics, project the 7-bit `weekdayMask` onto a 31-bit month mask, OR with `dayMask`, mask away ineligible days, and extract the match bit in constant time.
- **Measured Effect (10k workload)**:
  - C++20 `next_utc` (compiled vs baseline): `1,254,406` → **`10,975,744 ops/s`** (**8.75× speedup**; **40,399,307 ops/s** on 1M expressions).
  - TypeScript `next_utc` (compiled vs baseline): `210,499` → **`1,227,295 ops/s`** (**5.83× speedup**).
  - Python `next_utc` (compiled vs baseline): `60,436` → **`453,472 ops/s`** (**7.50× speedup**).
- **Verdict**: **Retained** across all 3 languages.

## 2. Cached Platform IANA Timezone Objects
- **Bottleneck in `cron-fast` v3.18.0**: `wallClockMs()` calls `date.toLocaleString("en-US", { timeZone })` on every invocation, recreating ICU formatter state and doing string `.split()`/`.map(Number)`. Similarly, uncached `std::chrono::locate_zone()` / `ZoneInfo()` perform repeated lookup/allocation.
- **Change**: Cache `Intl.DateTimeFormat` instances (using `formatToParts()`), `ZoneInfo` via `functools.lru_cache(maxsize=256)`, and `const std::chrono::time_zone*` under a mutex. Fast-path exact zero-offset aliases (`UTC`, `Etc/UTC`, `GMT`, `Etc/GMT`).
- **Measured Effect (`America/New_York`, 10k workload)**:
  - TypeScript vs `cron-fast` v3.18.0 reference: `4,846` → **`56,898 ops/s`** (**11.74× speedup**; **12.08×** vs TS baseline `4,710 ops/s`).
  - Python: `44,395` → **`137,901 ops/s`** (**3.11× speedup**).
  - C++20: `777,750` → **`2,350,508 ops/s`** (**3.02× speedup**; **2,564,333 ops/s** in the 1M run).
- **Verdict**: **Retained** — largest single real-world win for timezone-aware scheduling.

## 3. Compiled Expressions & Option-Aware LRU Cache
- **Change**: Introduce immutable `CompiledCron` plus bounded O(1) LRU cache keyed on `(allowSeconds, allowAliases, expression)` with `hits`, `misses`, `evictions`, and `hitRate` telemetry.
- **Measured Effect (10k workload, 99.9% hit rate)**:
  - C++20 parse: `1,671,263` → **`8,915,040 ops/s`** (**5.33×**; **20,664,615 ops/s** at 100% / 1M).
  - TypeScript parse: `641,412` → **`1,297,421 ops/s`** (**2.02×**; **1.90×** vs `cron-fast` `681,580 ops/s`).
  - Python parse: `127,874` → **`1,249,375 ops/s`** (**9.77×**).
- **Honest Trade-off (0% cache hit rate)**: Uncached compilation (`*_opt_parse_nocache`) is *slower* than bare parsing because it constructs bitmasks and compiled metadata (`ts_opt_parse_nocache`: `120,254 ops/s`, `py_opt_parse_nocache`: `72,775 ops/s`, `cpp_opt_parse_nocache`: `966,389 ops/s`). Removing redundant `.slice()` + `Object.freeze()` calls in TS `CompiledCron` boosted uncached compile by **+49.5%** (`80,451` → `120,254 ops/s`), and caching / reusing `CompiledCron` eliminates the overhead entirely for repeated schedules.
- **Verdict**: **Retained**; recommend `CompiledCron` or cache reuse in hot paths.

## 4. Parallel Batch Processing (Language-Dependent Scaling)
- **Measured Effect (10,000 timezone-aware `next` tasks, 4 workers vs sequential)**:
  - TypeScript (`worker_threads`): `44,287` → **`70,679 ops/s`** (**1.60× speedup**).
  - C++20 (`std::jthread`): `1,513,042` → **`1,535,603 ops/s`** (**1.01× speedup** on 10k; ~6.5 ms total so thread launch cost dominates at this small batch size).
  - Python (`ThreadPoolExecutor`): `93,360` → **`32,978 ops/s`** (**0.35× — slower** due to CPython's GIL serializing CPU-bound bytecode while adding thread overhead).
- **Verdict**: Retained as opt-in API with deterministic index ordering; document clearly that Python CPU-bound batches should stay sequential (or use multiprocessing) while Node `worker_threads` and C++20 `std::jthread` scale for larger workloads.
