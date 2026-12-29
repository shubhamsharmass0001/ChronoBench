# ChronoBench Verified Benchmark Results

All numbers below are actual measurements produced on this machine by `benchmarks/run_benchmarks.py` (see raw exports in [benchmarks.csv](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/reports/benchmarks.csv), [benchmarks.json](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/reports/benchmarks.json), and [benchmarks.html](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/reports/benchmarks.html)).

## Test Hardware & Runtime Versions
- **OS:** `Windows-11-10.0.26320-SP0`
- **CPU:** Intel Core i5-12400F (6 physical cores / 12 logical threads)
- **RAM:** 15.85 GB
- **C++ Compiler:** MSYS2 UCRT64 GCC 13.2.0 (`-std=c++20 -O3`)
- **Node.js:** `v20.14.0`
- **Python:** `3.12.10`
- **Reference:** `kbilkis/cron-fast` v3.18.0 (in-process via `tsx`, no CLI startup overhead)

## 10,000-Expression Comparison (In-Process, Warmed)

| Benchmark | Count | Throughput (ops/s) | Avg (µs) | P50 (µs) | P95 (µs) | P99 (µs) | Cache Hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cpp_opt_next_compiled_utc` | 10,000 | **10,975,743.6** | 0.0911 | 0.1 | 0.1 | 0.1 | — |
| `cpp_opt_parse_cached` | 10,000 | **8,915,039.7** | 0.1122 | 0.1 | 0.1 | 0.1 | 99.9% |
| `cpp_opt_next_utc` | 10,000 | **5,935,774.9** | 0.1685 | 0.1 | 0.2 | 0.3 | 99.9% |
| `cpp_opt_next_tz` | 10,000 | **2,350,507.7** | 0.4254 | 0.3 | 0.6 | 0.7 | — |
| `cpp_baseline_parse` | 10,000 | 1,671,262.6 | 0.5984 | 0.5 | 0.8 | 1.3 | — |
| `cpp_batch_par4_tz` | 10,000 | 1,535,603.0 | 0.6512 | — | — | — | — |
| `cpp_batch_seq_tz` | 10,000 | 1,513,042.4 | 0.6609 | — | — | — | — |
| `cpp_baseline_next_utc` | 10,000 | 1,254,406.1 | 0.7972 | 0.7 | 1.3 | 1.8 | — |
| `cpp_opt_parse_nocache` | 10,000 | 966,389.0 | 1.0348 | 1.0 | 1.4 | 1.7 | 0.0% |
| `cpp_baseline_next_tz` | 10,000 | 777,750.1 | 1.2858 | 1.0 | 2.1 | 2.4 | — |
| `ts_opt_parse_cached` | 10,000 | **1,297,420.7** | 0.7708 | 0.4 | 0.8 | 2.0 | 99.9% |
| `ts_opt_next_compiled_utc` | 10,000 | **1,227,295.0** | 0.8148 | 0.6 | 1.4 | 1.8 | — |
| `ref_cronfast_next_utc` | 10,000 | 1,085,611.3 | 0.9211 | — | — | — | — |
| `ts_opt_next_utc` | 10,000 | 825,484.4 | 1.2114 | 0.6 | 2.1 | 3.5 | 99.9% |
| `ref_cronfast_parse` | 10,000 | 681,579.6 | 1.4672 | — | — | — | — |
| `ts_baseline_parse` | 10,000 | 641,412.1 | 1.5591 | 1.2 | 3.2 | 5.1 | — |
| `ts_baseline_next_utc` | 10,000 | 210,499.3 | 4.7506 | 2.6 | 14.4 | 32.6 | — |
| `ts_opt_parse_nocache` | 10,000 | 120,254.0 | 8.3157 | 5.2 | 11.4 | 17.7 | 0.0% |
| `ts_batch_par4_tz` | 10,000 | **70,678.6** | 14.1486 | — | — | — | — |
| `ts_opt_next_tz` | 10,000 | **56,898.2** | 17.5752 | 15.6 | 28.9 | 37.8 | — |
| `ts_batch_seq_tz` | 10,000 | 44,286.7 | 22.5801 | — | — | — | — |
| `ref_cronfast_next_tz` | 2,000 | 4,845.6 | 206.3749 | — | — | — | — |
| `ts_baseline_next_tz` | 2,000 | 4,709.5 | 212.3384 | 158.7 | 337.8 | 612.7 | — |
| `py_opt_parse_cached` | 10,000 | **1,249,375.3** | 0.8004 | 0.6 | 1.0 | 1.4 | 99.9% |
| `py_opt_next_compiled_utc` | 10,000 | **453,471.6** | 2.2052 | 2.0 | 2.3 | 4.0 | — |
| `py_opt_next_utc` | 10,000 | 364,719.9 | 2.7418 | 2.4 | 5.2 | 7.5 | 99.9% |
| `py_opt_next_tz` | 10,000 | **137,901.0** | 7.2516 | 6.3 | 11.6 | 17.7 | — |
| `py_baseline_parse` | 10,000 | 127,873.8 | 7.8202 | 6.5 | 13.0 | 18.0 | — |
| `py_batch_seq_tz` | 10,000 | 93,360.4 | 10.7112 | — | — | — | — |
| `py_opt_parse_nocache` | 10,000 | 72,775.4 | 13.7409 | 12.8 | 19.8 | 27.2 | 0.0% |
| `py_baseline_next_utc` | 10,000 | 60,435.9 | 16.5465 | 12.0 | 44.8 | 51.3 | — |
| `py_baseline_next_tz` | 5,000 | 44,395.4 | 22.5249 | 17.5 | 50.5 | 66.7 | — |
| `py_batch_par4_tz` | 10,000 | 32,977.6 | 30.3236 | — | — | — | — |

## 1,000,000-Expression Run (C++20 Optimized)

| Benchmark | Count | Total (ms) | Throughput (ops/s) | Avg (µs) | P95 (µs) | P99 (µs) | Cache Hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cpp_opt_next_compiled_utc` | 1,000,000 | 24.753 | **40,399,306.7** | 0.0248 | 0.1 | 0.1 | — |
| `cpp_opt_parse_cached` | 1,000,000 | 48.392 | **20,664,615.4** | 0.0484 | 0.1 | 0.1 | 100.0% |
| `cpp_opt_next_utc` | 1,000,000 | 99.606 | **10,039,525.6** | 0.0996 | 0.1 | 0.2 | 100.0% |
| `cpp_opt_parse_nocache` | 1,000,000 | 634.462 | 1,576,139.3 | 0.6345 | 1.0 | 1.2 | 0.0% |
| `cpp_opt_next_tz` | 20,000 | 7.799 | **2,564,332.7** | 0.3900 | 0.5 | 0.6 | — |

## Charts
- [chart_parse_throughput.png](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/reports/chart_parse_throughput.png)
- [chart_next_utc_throughput.png](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/reports/chart_next_utc_throughput.png)
- [chart_tz_batch_throughput.png](file:///c:/Users/user/OneDrive/Desktop/ChronoBench/reports/chart_tz_batch_throughput.png)
