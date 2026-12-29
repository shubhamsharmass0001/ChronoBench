"""Public optimized scheduling API and sequential/parallel batch processor."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .cache import CacheStats, CronLRUCache
from .compiled import DEFAULT_MAX_ITERATIONS, CompiledCron
from .errors import CronError
from .parser import ParsedCron, parse_raw
from .timezone_utils import format_utc_iso, parse_iso_timestamp

_DEFAULT_CACHE: CronLRUCache[CompiledCron] = CronLRUCache(max_size=1024)


def configure_cache(max_size: int) -> None:
    _DEFAULT_CACHE.set_max_size(max_size)


def clear_cache() -> None:
    _DEFAULT_CACHE.clear()


def get_cache_stats() -> CacheStats:
    return _DEFAULT_CACHE.stats()


def compile_cron(
    expression: str,
    *,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    use_cache: bool = True,
) -> CompiledCron:
    if use_cache:
        key = CronLRUCache.make_key(
            expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases
        )
        cached = _DEFAULT_CACHE.get(key)
        if cached is not None:
            return cached
        compiled = CompiledCron.from_parsed(
            expression,
            parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases),
        )
        _DEFAULT_CACHE.set(key, compiled)
        return compiled
    return CompiledCron.from_parsed(
        expression,
        parse_raw(expression, allow_seconds=allow_seconds, allow_aliases=allow_aliases),
    )


def parse(
    expression: str,
    *,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    use_cache: bool = True,
) -> ParsedCron:
    return compile_cron(
        expression,
        allow_seconds=allow_seconds,
        allow_aliases=allow_aliases,
        use_cache=use_cache,
    ).parsed


def is_valid(
    expression: str,
    *,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    use_cache: bool = True,
) -> bool:
    try:
        compile_cron(
            expression,
            allow_seconds=allow_seconds,
            allow_aliases=allow_aliases,
            use_cache=use_cache,
        )
        return True
    except CronError:
        return False


def next_run(
    expression: str,
    *,
    from_dt: datetime | None = None,
    timezone: str | None = None,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    use_cache: bool = True,
) -> datetime:
    return compile_cron(
        expression,
        allow_seconds=allow_seconds,
        allow_aliases=allow_aliases,
        use_cache=use_cache,
    ).next_run(from_dt=from_dt, tz=timezone, max_iterations=max_iterations)


def previous_run(
    expression: str,
    *,
    from_dt: datetime | None = None,
    timezone: str | None = None,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    use_cache: bool = True,
) -> datetime:
    return compile_cron(
        expression,
        allow_seconds=allow_seconds,
        allow_aliases=allow_aliases,
        use_cache=use_cache,
    ).previous_run(from_dt=from_dt, tz=timezone, max_iterations=max_iterations)


def next_runs(
    expression: str,
    count: int,
    *,
    from_dt: datetime | None = None,
    timezone: str | None = None,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    use_cache: bool = True,
) -> list[datetime]:
    return compile_cron(
        expression,
        allow_seconds=allow_seconds,
        allow_aliases=allow_aliases,
        use_cache=use_cache,
    ).next_runs(count, from_dt=from_dt, tz=timezone, max_iterations=max_iterations)


def previous_runs(
    expression: str,
    count: int,
    *,
    from_dt: datetime | None = None,
    timezone: str | None = None,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    use_cache: bool = True,
) -> list[datetime]:
    return compile_cron(
        expression,
        allow_seconds=allow_seconds,
        allow_aliases=allow_aliases,
        use_cache=use_cache,
    ).previous_runs(count, from_dt=from_dt, tz=timezone, max_iterations=max_iterations)


def is_match(
    expression: str,
    dt: datetime,
    *,
    timezone: str | None = None,
    allow_seconds: bool = False,
    allow_aliases: bool = False,
    use_cache: bool = True,
) -> bool:
    return compile_cron(
        expression,
        allow_seconds=allow_seconds,
        allow_aliases=allow_aliases,
        use_cache=use_cache,
    ).is_match(dt, tz=timezone)


@dataclass(frozen=True, slots=True)
class BatchTask:
    expression: str
    operation: str
    timestamp: str | None = None
    timezone: str | None = None
    count: int = 1
    allow_seconds: bool = False
    allow_aliases: bool = False
    max_iterations: int = DEFAULT_MAX_ITERATIONS


def execute_batch_task(task: BatchTask, index: int) -> dict[str, Any]:
    try:
        op = task.operation
        if op == "validate":
            return {
                "index": index,
                "ok": True,
                "valid": is_valid(
                    task.expression,
                    allow_seconds=task.allow_seconds,
                    allow_aliases=task.allow_aliases,
                ),
            }
        compiled = compile_cron(
            task.expression,
            allow_seconds=task.allow_seconds,
            allow_aliases=task.allow_aliases,
        )
        if op == "parse":
            return {"index": index, "ok": True}
        if op == "describe":
            return {"index": index, "ok": True, "description": compiled.describe()}
        if task.timestamp is None:
            raise CronError("INVALID_TIMESTAMP", f"{op} requires timestamp", task.expression)
        ms = parse_iso_timestamp(task.timestamp)
        if op == "match":
            return {"index": index, "ok": True, "matched": compiled.is_match_ms(ms, task.timezone)}
        if op == "next":
            res = compiled.next_from_ms(ms, task.timezone, task.max_iterations)
            return {"index": index, "ok": True, "timestamps": [format_utc_iso(res)]}
        if op == "prev":
            res = compiled.prev_from_ms(ms, task.timezone, task.max_iterations)
            return {"index": index, "ok": True, "timestamps": [format_utc_iso(res)]}
        if op == "next_n":
            vals = compiled.next_runs_ms(task.count, ms, task.timezone, task.max_iterations)
            return {"index": index, "ok": True, "timestamps": [format_utc_iso(v) for v in vals]}
        if op == "prev_n":
            vals = compiled.prev_runs_ms(task.count, ms, task.timezone, task.max_iterations)
            return {"index": index, "ok": True, "timestamps": [format_utc_iso(v) for v in vals]}
        raise CronError("INVALID_OPERATION", f'Unknown operation: "{op}"', task.expression)
    except CronError as exc:
        return {"index": index, "ok": False, "error_code": exc.code, "error_message": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return {"index": index, "ok": False, "error_code": "INTERNAL_ERROR", "error_message": str(exc)}


def batch_evaluate_sequential(tasks: list[BatchTask]) -> list[dict[str, Any]]:
    return [execute_batch_task(t, i) for i, t in enumerate(tasks)]


def batch_evaluate_parallel(
    tasks: list[BatchTask], *, max_workers: int | None = None
) -> list[dict[str, Any]]:
    """Deterministic ordered batch evaluation using ThreadPoolExecutor."""
    if len(tasks) < 64:
        return batch_evaluate_sequential(tasks)
    workers = max_workers or 4
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(execute_batch_task, t, i) for i, t in enumerate(tasks)]
        results = [f.result() for f in futures]
    results.sort(key=lambda r: r["index"])
    return results
