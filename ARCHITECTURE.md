# ChronoBench Architecture

## High-Level System Architecture

```mermaid
flowchart TD
    Spec["SPECIFICATION.md<br/>(Shared Behavioral Contract)"]
    Spec --> TS["TypeScript Library<br/>(implementations/typescript)"]
    Spec --> PY["Python Library<br/>(implementations/python)"]
    Spec --> CPP["Modern C++20 Library<br/>(implementations/cpp)"]

    subgraph Core["Shared Internal Design (All 3 Languages)"]
        P["Scanner & Parser<br/>(5-field + opt-in 6-field & aliases)"]
        B["Bitset Compiler<br/>(uint64_t / int / split 32-bit masks)"]
        C["Option-Aware LRU Cache<br/>(hit/miss/eviction telemetry)"]
        TZ["Platform IANA TZ Layer<br/>(Intl / zoneinfo / std::chrono)"]
        S["Jump Scheduler<br/>(ctz/clz + Hinnant civil calendar)"]
        BT["Batch Evaluator<br/>(Sequential & Parallel Ordered)"]
    end

    TS --> CLI_TS["JSONL CLI (--mode baseline|optimized)"]
    PY --> CLI_PY["JSONL CLI (--mode baseline|optimized)"]
    CPP --> CLI_CPP["JSONL CLI (--mode baseline|optimized)"]

    GEN["Deterministic Generator<br/>(10,000+ cases, seeded)"] --> DIFF["Differential Test Engine<br/>(differential_testing/runner.py)"]
    CLI_TS --> DIFF
    CLI_PY --> DIFF
    CLI_CPP --> DIFF
    REF["Reference: kbilkis/cron-fast v3.18.0"] --> REFCHECK["verify_against_reference.py"]
    CLI_TS --> REFCHECK

    DIFF --> REP["reports/<br/>JSON, CSV, HTML, MD, PNG"]
    BENCH["benchmarks/run_benchmarks.py"] --> REP
    EVAL["evaluation/evaluator.py<br/>(8 Isolated Challenges)"] --> REP
```

## Module Breakdown

### 1. TypeScript (`implementations/typescript/src/`)
- `errors.ts` — Standardized `CronErrorCode` union and `CronError`.
- `bitmask.ts` — Zero-allocation `Mask60` (split `{ lo, hi }` 32-bit unsigned masks), `ctz32`, `clz32`, `nextBit`/`prevBit`, Howard Hinnant `daysFromCivil`/`civilFromDays`.
- `timezone.ts` — Zero-offset fast path (`UTC`, `Etc/UTC`, `GMT`, `Etc/GMT`), LRU-bounded `Intl.DateTimeFormat` cache (`formatToParts`), iterative wall-to-UTC solver handling DST gaps and repeated hours. Uncached `toLocaleString` retained for baseline benchmarking.
- `parser.ts` — Single-pass ASCII tokenizer, field-count error precedence, weekday `SUN` promotion, step name resolution, overflow-safe integer parsing, opt-in 6-field seconds and `@alias` support.
- `cache.ts` — O(1) `CronLRUCache` built on ES `Map` insertion order with option-aware keys (`allowSeconds|allowAliases\0expression`).
- `compiled.ts` — Immutable `CompiledCron` holding precomputed bitmasks and direct month/day/hour/minute/second bit-scan search.
- `baseline.ts` — Unoptimized baseline using linear array scans, uncached timezone conversion, and day-by-day traversal.
- `scheduler.ts` / `worker.ts` — Global cached API + `worker_threads` parallel batch processing with deterministic index restoration.
- `cli.ts` — Standardized JSONL stdin→stdout harness (`--mode baseline|optimized`).

### 2. Python (`implementations/python/chronobench/`)
- Mirrors every module in idiomatic Python 3.12 (`@dataclass(frozen=True, slots=True)`, arbitrary-precision `int` bitmasks using `bit_length()` and `x & -x`, `OrderedDict` + `RLock` thread-safe LRU cache, `functools.lru_cache` for `ZoneInfo`, `ThreadPoolExecutor` batch runner).

### 3. Modern C++20 (`implementations/cpp/`)
- Single public header `include/chronobench/cron.hpp` and implementation `src/cron.cpp`.
- Uses C++20 `<bit>` (`std::countr_zero`, `std::countl_zero`), `uint64_t`/`uint32_t` bitmasks, `<chrono>` native IANA tzdb (`std::chrono::locate_zone`, `local_info::ambiguous` / `nonexistent`), `std::list` + `std::unordered_map` + `std::mutex` LRU cache, and `std::jthread` parallel batch execution.
- Zero external runtime dependencies; optional GoogleTest integration in `CMakeLists.txt` with a standalone GTest-compatible test runner fallback.

## Data Flow & Isolation Guarantees

1. **Differential Testing**: All 6 implementation targets (`ts_opt`, `py_opt`, `cpp_opt`, `ts_base`, `py_base`, `cpp_base`) consume identical JSONL lines over stdin and emit normalized JSONL responses over stdout. Responses are compared field-by-field after normalizing error codes and UTC ISO timestamps (`YYYY-MM-DDTHH:MM:SS.000Z`).
2. **AI Coding Agent Evaluation**: Each challenge stores `held_out/` (reference solution + held-out tests) completely separate from `starter/`. During grading, `evaluator.py` copies **only** the candidate's entry file into a fresh `tempfile.TemporaryDirectory()`, compiles/executes it with a timeout and memory measurement, and evaluates public + held-out tests from the orchestrator process outside the sandbox.

## Time and Space Complexity

| Operation | Baseline | Optimized |
| --- | --- | --- |
| Parse expression (cold) | $O(L + R)$ | $O(L + R)$ |
| Parse expression (cache hit) | $O(L + R)$ | $O(1)$ avg (hash lookup + list splice) |
| Single date match (`isMatch`) | $O(60 + 24 + 31 + 12 + 7)$ linear scan | $O(1)$ bitwise shift & mask |
| Next/prev time-of-day step | $O(N)$ linear seek | $O(1)$ hardware `ctz`/`clz` |
| Next/prev day jump (per month) | $O(31)$ days checked sequentially | $O(1)$ 32-bit day-of-month + weekday bitmask projection |
| Space per compiled expression | Vectors/arrays (~120–160 ints) | 40–64 bytes of bitmasks (+ frozen parsed lists for API inspection) |
| LRU cache operations | N/A | $O(1)$ get/put/evict, $O(C)$ memory for capacity $C$ |

## Key Design Decisions & Trade-offs

- **Native platform IANA tzdb vs bundled DB**: Zero manual tzdata maintenance, always respects OS/ICU/tzdata updates, at the cost of tiny cross-runtime formatting quirks (mitigated via cached formatters and explicit DST gap/overlap policies).
- **Split 32-bit masks in TypeScript vs `BigInt`**: JS `BigInt` allocates heap objects per arithmetic op; split `{ lo, hi }` 32-bit unsigned integers stay purely in V8 SMIs/registers and use native `Math.clz32`.
- **Correctness-first evaluation gating**: Performance and memory scores (25% combined) are strictly zero unless functional (50%) and edge-case (20%) tests pass 100%, preventing reward hacking with fast wrong stubs.
- **No unnecessary web layer**: Focused strictly on algorithms, systems programming, differential testing, and reproducible benchmarking.
