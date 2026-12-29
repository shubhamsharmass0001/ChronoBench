"""Thread-safe, option-aware LRU expression cache."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class CacheStats:
    size: int
    max_size: int
    hits: int
    misses: int
    evictions: int
    hit_rate: float


class CronLRUCache(Generic[T]):
    """Bounded LRU cache with O(1) lookup, insertion, and eviction."""

    def __init__(self, max_size: int = 1024) -> None:
        self._lock = RLock()
        self._store: OrderedDict[str, T] = OrderedDict()
        self._max_size = max(0, int(max_size))
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    @staticmethod
    def make_key(expression: str, *, allow_seconds: bool = False, allow_aliases: bool = False) -> str:
        s = "1" if allow_seconds else "0"
        a = "1" if allow_aliases else "0"
        return f"{s}{a}\0{expression}"

    def get(self, key: str) -> T | None:
        with self._lock:
            if self._max_size == 0:
                self._misses += 1
                return None
            value = self._store.get(key)
            if value is None:
                self._misses += 1
                return None
            self._hits += 1
            self._store.move_to_end(key)
            return value

    def set(self, key: str, value: T) -> None:
        with self._lock:
            if self._max_size == 0:
                return
            if key in self._store:
                self._store.move_to_end(key)
                self._store[key] = value
                return
            if len(self._store) >= self._max_size:
                self._store.popitem(last=False)
                self._evictions += 1
            self._store[key] = value

    def set_max_size(self, max_size: int) -> None:
        with self._lock:
            self._max_size = max(0, int(max_size))
            while len(self._store) > self._max_size:
                self._store.popitem(last=False)
                self._evictions += 1

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._hits = 0
            self._misses = 0
            self._evictions = 0

    def stats(self) -> CacheStats:
        with self._lock:
            total = self._hits + self._misses
            return CacheStats(
                size=len(self._store),
                max_size=self._max_size,
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
                hit_rate=0.0 if total == 0 else self._hits / total,
            )
