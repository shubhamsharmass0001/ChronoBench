# ChronoBench Performance Benchmarks

## Hardware & Environment

- **OS:** Windows-11-10.0.26320-SP0
- **CPU:** Intel64 Family 6 Model 151 Stepping 5, GenuineIntel (6C / 12T)
- **RAM:** 15.85 GB
- **Python:** 3.12.10
- **Node.js:** v20.14.0

## Workload: 10,000 Expressions

| benchmark | count | throughput_ops_s | avg_us | p50_us | p95_us | p99_us | cache_hit_rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cpp_baseline_parse | 10000 | 1671262.6 | 0.5984 | 0.5 | 0.8 | 1.3 | 0.0 |
| cpp_baseline_next_utc | 10000 | 1254406.1 | 0.7972 | 0.7 | 1.3 | 1.8 | 0.0 |
| cpp_baseline_next_tz | 10000 | 777750.1 | 1.2858 | 1.0 | 2.1 | 2.4 | 0.0 |
| cpp_opt_parse_nocache | 10000 | 966389.0 | 1.0348 | 1.0 | 1.4 | 1.7 | 0.0 |
| cpp_opt_parse_cached | 10000 | 8915039.7 | 0.1122 | 0.1 | 0.1 | 0.1 | 0.999 |
| cpp_opt_next_compiled_utc | 10000 | 10975743.6 | 0.0911 | 0.1 | 0.1 | 0.1 | 0.0 |
| cpp_opt_next_utc | 10000 | 5935774.9 | 0.1685 | 0.1 | 0.2 | 0.3 | 0.999 |
| cpp_opt_next_tz | 10000 | 2350507.7 | 0.4254 | 0.3 | 0.6 | 0.7 | 0.0 |
| cpp_batch_seq_tz | 10000 | 1513042.4 | 0.6609 | 0.0 | 0.0 | 0.0 | 0.0 |
| cpp_batch_par4_tz | 10000 | 1535603.0 | 0.6512 | 0.0 | 0.0 | 0.0 | 0.0 |
| ts_baseline_parse | 10000 | 641412.1 | 1.5591 | 1.2 | 3.2 | 5.1 | 0.0 |
| ts_baseline_next_utc | 10000 | 210499.3 | 4.7506 | 2.6 | 14.4 | 32.6 | 0.0 |
| ts_baseline_next_tz | 2000 | 4709.5 | 212.3384 | 158.7 | 337.8 | 612.7 | 0.0 |
| ts_opt_parse_nocache | 10000 | 120254.0 | 8.3157 | 5.2 | 11.4 | 17.7 | 0.0 |
| ts_opt_parse_cached | 10000 | 1297420.7 | 0.7708 | 0.4 | 0.8 | 2.0 | 0.999 |
| ts_opt_next_compiled_utc | 10000 | 1227295.0 | 0.8148 | 0.6 | 1.4 | 1.8 | 0.0 |
| ts_opt_next_utc | 10000 | 825484.4 | 1.2114 | 0.6 | 2.1 | 3.5 | 0.999 |
| ts_opt_next_tz | 10000 | 56898.2 | 17.5752 | 15.6 | 28.9 | 37.8 | 0.0 |
| ts_batch_seq_tz | 10000 | 44286.7 | 22.5801 | 0.0 | 0.0 | 0.0 | 0.0 |
| ts_batch_par4_tz | 10000 | 70678.6 | 14.1486 | 0.0 | 0.0 | 0.0 | 0.0 |
| py_baseline_parse | 10000 | 127873.8 | 7.8202 | 6.5 | 13.0 | 18.0 | 0.0 |
| py_baseline_next_utc | 10000 | 60435.9 | 16.5465 | 12.0 | 44.8 | 51.3 | 0.0 |
| py_baseline_next_tz | 5000 | 44395.4 | 22.5249 | 17.5 | 50.5 | 66.7 | 0.0 |
| py_opt_parse_nocache | 10000 | 72775.4 | 13.7409 | 12.8 | 19.8 | 27.2 | 0.0 |
| py_opt_parse_cached | 10000 | 1249375.3 | 0.8004 | 0.6 | 1.0 | 1.4 | 0.999 |
| py_opt_next_compiled_utc | 10000 | 453471.6 | 2.2052 | 2.0 | 2.3 | 4.0 | 0.0 |
| py_opt_next_utc | 10000 | 364719.9 | 2.7418 | 2.4 | 5.2 | 7.5 | 0.999 |
| py_opt_next_tz | 10000 | 137901.0 | 7.2516 | 6.3 | 11.6 | 17.7 | 0.0 |
| py_batch_seq_tz | 10000 | 93360.4 | 10.7112 | 0.0 | 0.0 | 0.0 | 0.0 |
| py_batch_par4_tz | 10000 | 32977.6 | 30.3236 | 0.0 | 0.0 | 0.0 | 0.0 |
| ref_cronfast_parse | 10000 | 681579.6 | 1.4672 | 0.0 | 0.0 | 0.0 | 0.0 |
| ref_cronfast_next_utc | 10000 | 1085611.3 | 0.9211 | 0.0 | 0.0 | 0.0 | 0.0 |
| ref_cronfast_next_tz | 2000 | 4845.6 | 206.3749 | 0.0 | 0.0 | 0.0 | 0.0 |

## Workload: 1,000,000 Expressions (C++20 Optimized)

| benchmark | count | total_ms | throughput_ops_s | avg_us | p95_us | p99_us | cache_hit_rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cpp_opt_parse_nocache | 1000000 | 634.462 | 1576139.3 | 0.6345 | 1.0 | 1.2 | 0.0 |
| cpp_opt_parse_cached | 1000000 | 48.392 | 20664615.4 | 0.0484 | 0.1 | 0.1 | 1.0 |
| cpp_opt_next_compiled_utc | 1000000 | 24.753 | 40399306.7 | 0.0248 | 0.1 | 0.1 | 0.0 |
| cpp_opt_next_utc | 1000000 | 99.606 | 10039525.6 | 0.0996 | 0.1 | 0.2 | 1.0 |
| cpp_opt_next_tz | 20000 | 7.799 | 2564332.7 | 0.39 | 0.5 | 0.6 | 0.0 |
| cpp_batch_seq_tz | 10000 | 6.568 | 1522487.1 | 0.6568 | 0.0 | 0.0 | 0.0 |
| cpp_batch_par4_tz | 10000 | 6.537 | 1529800.5 | 0.6537 | 0.0 | 0.0 | 0.0 |
