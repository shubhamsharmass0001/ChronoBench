import type { CacheStats, ParseOptions } from "./types.js";

/**
 * Option-aware O(1) LRU cache backed by ES Map insertion order.
 */
export class CronLRUCache<T> {
  private readonly store = new Map<string, T>();
  private maxSizeLimit: number;
  private hitsCount = 0;
  private missesCount = 0;
  private evictionsCount = 0;

  constructor(maxSize = 512) {
    this.maxSizeLimit = Math.max(0, Math.floor(maxSize));
  }

  static makeKey(expression: string, options?: ParseOptions): string {
    const s = options?.allowSeconds === true ? "1" : "0";
    const a = options?.allowAliases === true ? "1" : "0";
    return `${s}${a}\0${expression}`;
  }

  get(key: string): T | undefined {
    if (this.maxSizeLimit === 0) {
      this.missesCount++;
      return undefined;
    }
    const entry = this.store.get(key);
    if (entry === undefined) {
      this.missesCount++;
      return undefined;
    }
    this.hitsCount++;
    // Refresh recency
    this.store.delete(key);
    this.store.set(key, entry);
    return entry;
  }

  set(key: string, value: T): void {
    if (this.maxSizeLimit === 0) return;
    if (this.store.has(key)) {
      this.store.delete(key);
    } else if (this.store.size >= this.maxSizeLimit) {
      const oldestKey = this.store.keys().next().value;
      if (oldestKey !== undefined) {
        this.store.delete(oldestKey);
        this.evictionsCount++;
      }
    }
    this.store.set(key, value);
  }

  setMaxSize(maxSize: number): void {
    this.maxSizeLimit = Math.max(0, Math.floor(maxSize));
    while (this.store.size > this.maxSizeLimit) {
      const oldestKey = this.store.keys().next().value;
      if (oldestKey === undefined) break;
      this.store.delete(oldestKey);
      this.evictionsCount++;
    }
  }

  clear(): void {
    this.store.clear();
    this.hitsCount = 0;
    this.missesCount = 0;
    this.evictionsCount = 0;
  }

  stats(): CacheStats {
    const total = this.hitsCount + this.missesCount;
    return {
      size: this.store.size,
      maxSize: this.maxSizeLimit,
      hits: this.hitsCount,
      misses: this.missesCount,
      evictions: this.evictionsCount,
      hitRate: total === 0 ? 0 : this.hitsCount / total,
    };
  }
}
