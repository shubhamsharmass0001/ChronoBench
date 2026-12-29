# Differential Testing Report

- **Total cases:** 10000
- **Consistent across all targets:** 10000 (100.0000%)
- **Mismatches:** 0
- **Targets:** `ts_opt, py_opt, cpp_opt, ts_base, py_base, cpp_base`

## Wall Time (including CLI invocation & JSONL I/O)

| Target | Time (s) |
| --- | ---: |
| `ts_opt` | 0.4687 |
| `py_opt` | 0.7192 |
| `cpp_opt` | 0.0834 |
| `ts_base` | 1.8945 |
| `py_base` | 0.6847 |
| `cpp_base` | 0.0798 |

## Breakdown by Operation

| Operation | Total | Matched |
| --- | ---: | ---: |
| `describe` | 458 | 458 |
| `match` | 899 | 899 |
| `next` | 3522 | 3522 |
| `next_n` | 1152 | 1152 |
| `parse` | 252 | 252 |
| `prev` | 2343 | 2343 |
| `prev_n` | 709 | 709 |
| `validate` | 665 | 665 |
