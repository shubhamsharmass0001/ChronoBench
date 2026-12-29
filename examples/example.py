"""Idiomatic Python API usage example for ChronoBench."""

from datetime import datetime, timezone
from chronobench import compile_cron, get_cache_stats, next_runs, previous_runs

from_dt = datetime(2026, 3, 15, 14, 30, tzinfo=timezone.utc)
compiled = compile_cron("0 9 * * mon-fri")

print("Description:", compiled.describe())
print("Next 3 (NY):", [d.isoformat() for d in compiled.next_runs(3, from_dt=from_dt, tz="America/New_York")])
print("Prev 2 (IST):", [d.isoformat() for d in previous_runs("0 9 * * mon-fri", 2, from_dt=from_dt, timezone="Asia/Kolkata")])
print("With alias:", [d.isoformat() for d in next_runs("@daily", 2, from_dt=from_dt, allow_aliases=True)])
print("Cache stats:", get_cache_stats())
