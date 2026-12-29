export interface ParseOptions {
  /** Enable 6-field expressions with leading seconds field (0-59). Default: false. */
  allowSeconds?: boolean;
  /** Enable @yearly/@monthly/@weekly/@daily/@hourly aliases. Default: false. */
  allowAliases?: boolean;
}

export interface CronOptions extends ParseOptions {
  /** IANA timezone identifier (e.g., "America/New_York"). Defaults to UTC. */
  timezone?: string;
  /** Reference instant to schedule from. Defaults to current time. */
  from?: Date;
  /** Maximum month iterations for day/month search. Default: 1000. */
  maxIterations?: number;
  /** Enable LRU expression cache lookup/insert. Default: true for optimized API. */
  useCache?: boolean;
}

export interface ParsedCron {
  second: number[];
  minute: number[];
  hour: number[];
  day: number[];
  month: number[]; // 0-indexed (0=Jan..11=Dec)
  weekday: number[]; // 0-indexed (0=Sun..6=Sat)
  secondIsWildcard: boolean;
  minuteIsWildcard: boolean;
  hourIsWildcard: boolean;
  dayIsWildcard: boolean;
  monthIsWildcard: boolean;
  weekdayIsWildcard: boolean;
  hasSeconds: boolean;
}

export interface Mask60 {
  readonly lo: number; // bits 0..31 (unsigned 32-bit via >>> 0)
  readonly hi: number; // bits 32..59 (unsigned 32-bit via >>> 0)
}

export interface CacheStats {
  size: number;
  maxSize: number;
  hits: number;
  misses: number;
  evictions: number;
  hitRate: number;
}

export interface BatchTask {
  expression: string;
  operation: "validate" | "parse" | "next" | "prev" | "next_n" | "prev_n" | "match" | "describe";
  timestamp?: string;
  timezone?: string;
  count?: number;
  allowSeconds?: boolean;
  allowAliases?: boolean;
  maxIterations?: number;
}

export interface BatchResult {
  index: number;
  ok: boolean;
  timestamps?: string[];
  matched?: boolean;
  valid?: boolean;
  description?: string;
  errorCode?: string;
  errorMessage?: string;
}

export interface JsonlRequest {
  id?: string | number;
  expression: string;
  timestamp?: string | null;
  timezone?: string | null;
  operation: string;
  count?: number;
  options?: {
    allowSeconds?: boolean;
    allowAliases?: boolean;
    maxIterations?: number;
    useCache?: boolean;
  };
}

export interface JsonlResponse {
  id?: string | number;
  ok: boolean;
  timestamps: string[];
  valid?: boolean;
  matched?: boolean;
  description?: string;
  parsed?: {
    minute: number[];
    hour: number[];
    day: number[];
    month: number[];
    weekday: number[];
    second?: number[];
    hasSeconds: boolean;
    minuteIsWildcard: boolean;
    hourIsWildcard: boolean;
    dayIsWildcard: boolean;
    monthIsWildcard: boolean;
    weekdayIsWildcard: boolean;
  };
  error_code: string | null;
  error_message: string | null;
  metadata: {
    language: "typescript";
    mode: "baseline" | "optimized";
    elapsed_us: number;
  };
}
