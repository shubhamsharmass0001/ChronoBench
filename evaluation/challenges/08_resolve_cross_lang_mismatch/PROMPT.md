# Challenge 08: Resolve Cross-Language Behavioral Inconsistency

## Task
Fix the parser inconsistency in `starter/solution.py` where:
1. `INVALID_MINUTE` fires before `INVALID_FIELD_COUNT` on `"60 0 1 1"` (wrong precedence).
2. `"0 0 31 2 1"` is rejected as `IMPOSSIBLE_DATE` even though weekday `1` enables OR semantics.
3. `"0 0 * * MON-SUN"` is rejected as reversed range (`1 > 0`) instead of promoting end `SUN` to `7` and normalizing to `[0,1,2,3,4,5,6]`.
4. `"0 0 * * 7"` fails to normalize `7 -> 0`.
