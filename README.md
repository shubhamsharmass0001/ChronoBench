# ChronoBench — Cross-Language Cron Parsing, Scheduling & Differential Testing Framework

An independent, production-quality cross-language cron parsing, scheduling, optimization, differential testing, and AI coding agent evaluation framework in **Modern C++20**, **Python 3.12**, and **TypeScript (strict)** 

## Highlights

- **100.00% Cross-Language Parity**: **10,000 / 10,000** randomized + edge-case tests matched across all 6 implementations (`ts_opt`, `py_opt`, `cpp_opt`, `ts_base`, `py_base`, `cpp_base`) over a standardized JSONL interface, plus **1,000 / 1,000** agreement with original `kbilkis/cron-fast` v3.18.0.
- **Verified Performance**:
  - **C++20 Optimized (1M exprs)**: **40.4M ops/s** compiled `nextRun` UTC, **20.7M ops/s** cached parse, **2.56M ops/s** timezone-aware (`America/New_York`).
  - **TypeScript Optimized vs `cron-fast` v3.18.0**: **11.7× faster** on timezone-aware scheduling (**56.9k vs 4.8k ops/s**) via cached `Intl.DateTimeFormat` + `formatToParts()`.
  - **Python Optimized vs Baseline**: **9.77× faster** cached parse (**1.25M ops/s**), **7.50× faster** compiled `nextRun` UTC (**453k ops/s**), **3.11× faster** timezone-aware (**138k ops/s**).
- **8 Isolated AI Coding Agent Benchmark Challenges** with starter code, public tests, isolated held-out tests, reference solutions, Dockerfiles, and a correctness-gated weighted scoring evaluator (50% functional, 20% edge cases, 15% performance, 10% memory, 5% regression).
- **Zero manual timezone databases**: uses native `std::chrono` IANA tzdb (C++20), `zoneinfo` (Python), and `Intl.DateTimeFormat` (TypeScript).

## Architecture

```mermaid
flowchart LR
    SPEC["SPECIFICATION.md"] --> TS["TypeScript<br/>(Bitmask + Intl Cache + Workers)"]
    SPEC --> PY["Python 3.12<br/>(Bitmask + ZoneInfo Cache)"]
    SPEC --> CPP["C++20<br/>(uint64_t + chrono tzdb + jthread)"]
    TS --> DIFF["Differential Testing<br/>(10,000+ JSONL Cases)"]
    PY --> DIFF
    CPP --> DIFF
    REF["kbilkis/cron-fast<br/>v3.18.0"] --> DIFF
    DIFF --> REPORTS["CSV / JSON / HTML / MD / PNG"]
    EVAL["8 Isolated AI Agent<br/>Challenges"] --> REPORTS
```

See [ARCHITECTURE.md](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/ARCHITECTURE.md), [OPTIMIZATIONS.md](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/OPTIMIZATIONS.md), [BENCHMARK_RESULTS.md](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/BENCHMARK_RESULTS.md), [SPECIFICATION.md](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/SPECIFICATION.md), and [INTERVIEW_PREPARATION.md](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/INTERVIEW_PREPARATION.md).

## Quick Start

### Linux / macOS / Docker
```bash
make setup
make build
make test
make differential-test
make benchmark
make evaluate
```

### Windows (PowerShell)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\chronobench.ps1 build
powershell -ExecutionPolicy Bypass -File .\scripts\chronobench.ps1 test
powershell -ExecutionPolicy Bypass -File .\scripts\chronobench.ps1 differential-test
powershell -ExecutionPolicy Bypass -File .\scripts\chronobench.ps1 benchmark
powershell -ExecutionPolicy Bypass -File .\scripts\chronobench.ps1 evaluate
```

## API Examples

### TypeScript
```ts
import { compile, previousRuns, nextRuns } from "./implementations/typescript/dist/index.js";
const job = compile("0 9 * * mon-fri");
const next = job.nextRuns(3, { from: new Date("2026-03-15T14:30:00Z"), timezone: "America/New_York" });
const prev = previousRuns("0 9 * * mon-fri", 2, { timezone: "Asia/Kolkata" });
const daily = nextRuns("@daily", 2, { allowAliases: true });
```

### Python
```python
from datetime import datetime, timezone
from chronobench import compile_cron, previous_runs, next_runs
job = compile_cron("0 9 * * mon-fri")
nxt = job.next_runs(3, from_dt=datetime(2026, 3, 15, 14, 30, tzinfo=timezone.utc), tz="America/New_York")
prv = previous_runs("0 9 * * mon-fri", 2, timezone="Asia/Kolkata")
daily = next_runs("@daily", 2, allow_aliases=True)
```

### C++20
```cpp
#include "chronobench/cron.hpp"
auto job = chronobench::compile("0 9 * * mon-fri");
auto from = chronobench::parse_iso_timestamp_ms("2026-03-15T14:30:00Z");
auto runs = job->next_runs_ms(3, from, "America/New_York");
```

## Verified Results Summary

| Verification Suite | Result |
| --- | --- |
| TypeScript Vitest + `fast-check` | **12 / 12 passed** |
| Python Pytest + Hypothesis | **11 / 11 passed** |
| C++20 Unit Tests (`chronobench_tests`) | **8 / 8 suites, 1,535 checks passed** |
| Cross-Language Differential Test (6 targets) | **10,000 / 10,000 (100.0000%) matched** |
| Reference Comparison (`cron-fast` v3.18.0) | **1,000 / 1,000 (100.00%) matched** |
| AI Coding Agent Eval Calibration (8 challenges) | **All 8 starters fail; all 8 references score 95.90–100.00** |

## Attribution & License

MIT License — see [LICENSE](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/LICENSE) and [THIRD_PARTY_NOTICES.md](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/THIRD_PARTY_NOTICES.md).  
Inspired by and behaviorally aligned with [`kbilkis/cron-fast`](https://github.com/kbilkis/cron-fast) v3.18.0 (MIT, Copyright © 2026 Kasparas Bilkis).

## Known Limitations
- Uncached `CompiledCron` construction incurs overhead vs bare parsing when cache hit rate is 0%.
- Python `ThreadPoolExecutor` is slower than sequential for CPU-bound tasks due to CPython's GIL (`0.35×` at 10k items).
- Local MSYS2 toolchain lacks preinstalled GoogleTest and Docker; C++20 tests use a GTest-compatible standalone runner fallback when `GTest` is absent, while `CMakeLists.txt` and `Dockerfile` support full GoogleTest automatically on Linux/Docker/macOS.
