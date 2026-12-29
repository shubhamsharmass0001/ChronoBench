#pragma once

#include <chrono>
#include <cstdint>
#include <list>
#include <memory>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace chronobench {

class CronError : public std::runtime_error {
public:
    CronError(std::string code, std::string message, std::string expression = {})
        : std::runtime_error(std::move(message)),
          code_(std::move(code)),
          expression_(std::move(expression)) {}

    [[nodiscard]] const std::string& code() const noexcept { return code_; }
    [[nodiscard]] const std::string& expression() const noexcept { return expression_; }

private:
    std::string code_;
    std::string expression_;
};

struct ParseOptions {
    bool allow_seconds = false;
    bool allow_aliases = false;
};

struct CronOptions {
    bool allow_seconds = false;
    bool allow_aliases = false;
    std::optional<std::string> timezone;
    std::optional<std::int64_t> from_ms; // UTC epoch milliseconds
    int max_iterations = 1000;
    bool use_cache = true;
};

struct ParsedCron {
    std::vector<int> second;
    std::vector<int> minute;
    std::vector<int> hour;
    std::vector<int> day;
    std::vector<int> month;   // 0-indexed (0=Jan..11=Dec)
    std::vector<int> weekday; // 0-indexed (0=Sun..6=Sat)
    bool second_is_wildcard = false;
    bool minute_is_wildcard = false;
    bool hour_is_wildcard = false;
    bool day_is_wildcard = false;
    bool month_is_wildcard = false;
    bool weekday_is_wildcard = false;
    bool has_seconds = false;
};

struct CacheStats {
    std::size_t size = 0;
    std::size_t max_size = 0;
    std::uint64_t hits = 0;
    std::uint64_t misses = 0;
    std::uint64_t evictions = 0;
    double hit_rate = 0.0;
};

struct CivilDate {
    int year;
    int month0; // 0..11
    int day;    // 1..31
};

// Gregorian calendar helpers (Howard Hinnant)
bool is_leap_year(int year) noexcept;
int get_days_in_month(int year, int month0) noexcept;
std::int64_t days_from_civil(int year, int month0, int day) noexcept;
CivilDate civil_from_days(std::int64_t days) noexcept;
int weekday_from_days(std::int64_t days) noexcept;

// ISO 8601 UTC helpers
std::int64_t parse_iso_timestamp_ms(std::string_view iso);
std::string format_utc_iso_ms(std::int64_t utc_ms);

// Timezone helpers backed by C++20 std::chrono IANA tzdb
bool is_zero_offset_timezone(std::string_view tz) noexcept;
void validate_timezone(std::string_view tz);
void clear_timezone_cache();
std::int64_t wall_clock_ms_cached(std::int64_t utc_ms, std::string_view tz);
std::int64_t local_wall_to_utc_cached(std::int64_t target_wall_ms, std::string_view tz);
std::int64_t wall_clock_ms_baseline(std::int64_t utc_ms, std::string_view tz);
std::int64_t local_wall_to_utc_baseline(std::int64_t target_wall_ms, std::string_view tz);

// Core parsing and description
ParsedCron parse_raw(std::string_view expression, const ParseOptions& options = {});
std::string describe_parsed(const ParsedCron& parsed);
std::string describe(std::string_view expression, const ParseOptions& options = {});

// Immutable bitmask-compiled cron expression (uint64_t masks + hardware bit scan)
class CompiledCron {
public:
    CompiledCron(std::string expression, ParsedCron parsed);

    CompiledCron(const CompiledCron&) = default;
    CompiledCron(CompiledCron&&) noexcept = default;
    CompiledCron& operator=(const CompiledCron&) = default;
    CompiledCron& operator=(CompiledCron&&) noexcept = default;

    [[nodiscard]] const std::string& expression() const noexcept { return expression_; }
    [[nodiscard]] const ParsedCron& parsed() const noexcept { return parsed_; }
    [[nodiscard]] bool has_seconds() const noexcept { return has_seconds_; }

    [[nodiscard]] bool matches_wall_ms(std::int64_t wall_ms) const noexcept;
    [[nodiscard]] bool is_match_ms(std::int64_t utc_ms, const std::optional<std::string>& tz = std::nullopt) const;

    [[nodiscard]] std::int64_t next_from_ms(
        std::int64_t from_ms,
        const std::optional<std::string>& tz = std::nullopt,
        int max_iterations = 1000) const;

    [[nodiscard]] std::int64_t prev_from_ms(
        std::int64_t from_ms,
        const std::optional<std::string>& tz = std::nullopt,
        int max_iterations = 1000) const;

    [[nodiscard]] std::vector<std::int64_t> next_runs_ms(
        int count,
        std::int64_t from_ms,
        const std::optional<std::string>& tz = std::nullopt,
        int max_iterations = 1000) const;

    [[nodiscard]] std::vector<std::int64_t> prev_runs_ms(
        int count,
        std::int64_t from_ms,
        const std::optional<std::string>& tz = std::nullopt,
        int max_iterations = 1000) const;

    [[nodiscard]] std::string describe() const;

    [[nodiscard]] std::uint64_t second_mask() const noexcept { return second_mask_; }
    [[nodiscard]] std::uint64_t minute_mask() const noexcept { return minute_mask_; }
    [[nodiscard]] std::uint32_t hour_mask() const noexcept { return hour_mask_; }
    [[nodiscard]] std::uint32_t day_mask() const noexcept { return day_mask_; }
    [[nodiscard]] std::uint32_t month_mask() const noexcept { return month_mask_; }
    [[nodiscard]] std::uint32_t weekday_mask() const noexcept { return weekday_mask_; }

private:
    std::int64_t find_day(std::int64_t start_days, bool forward, int max_iterations) const;
    std::int64_t find_wall_ms(std::int64_t start_wall_ms, bool forward, int max_iterations) const;

    std::string expression_;
    ParsedCron parsed_;
    bool has_seconds_ = false;
    std::uint64_t second_mask_ = 0;
    std::uint64_t minute_mask_ = 0;
    std::uint32_t hour_mask_ = 0;
    std::uint32_t day_mask_ = 0;
    std::uint32_t month_mask_ = 0;
    std::uint32_t weekday_mask_ = 0;
    int first_second_ = 0;
    int last_second_ = 0;
    int first_minute_ = 0;
    int last_minute_ = 0;
    int first_hour_ = 0;
    int last_hour_ = 0;
    bool all_days_ = false;
    bool second_is_wildcard_ = false;
    bool minute_is_wildcard_ = false;
    bool hour_is_wildcard_ = false;
    bool day_is_wildcard_ = false;
    bool month_is_wildcard_ = false;
    bool weekday_is_wildcard_ = false;
};

// Thread-safe LRU cache with option-aware keys
class CronLRUCache {
public:
    explicit CronLRUCache(std::size_t max_size = 1024) : max_size_(max_size) {}

    static std::string make_key(std::string_view expression, const ParseOptions& options);

    std::shared_ptr<const CompiledCron> get(const std::string& key);
    void put(const std::string& key, std::shared_ptr<const CompiledCron> value);
    void set_max_size(std::size_t max_size);
    void clear();
    [[nodiscard]] CacheStats stats() const;

private:
    using Entry = std::pair<std::string, std::shared_ptr<const CompiledCron>>;
    mutable std::mutex mutex_;
    std::size_t max_size_;
    std::list<Entry> list_;
    std::unordered_map<std::string, std::list<Entry>::iterator> map_;
    std::uint64_t hits_ = 0;
    std::uint64_t misses_ = 0;
    std::uint64_t evictions_ = 0;
};

// Global optimized API
void configure_cache(std::size_t max_size);
void clear_cache();
CacheStats get_cache_stats();

std::shared_ptr<const CompiledCron> compile(
    std::string_view expression,
    const ParseOptions& options = {},
    bool use_cache = true);

ParsedCron parse(std::string_view expression, const ParseOptions& options = {}, bool use_cache = true);
bool is_valid(std::string_view expression, const ParseOptions& options = {}, bool use_cache = true);
bool is_match(std::string_view expression, std::int64_t utc_ms, const CronOptions& options = {});
std::int64_t next_run_ms(std::string_view expression, const CronOptions& options = {});
std::int64_t previous_run_ms(std::string_view expression, const CronOptions& options = {});
std::vector<std::int64_t> next_runs_ms(std::string_view expression, int count, const CronOptions& options = {});
std::vector<std::int64_t> previous_runs_ms(std::string_view expression, int count, const CronOptions& options = {});

// Batch evaluation
struct BatchTask {
    std::string expression;
    std::string operation;
    std::optional<std::string> timestamp;
    std::optional<std::string> timezone;
    int count = 1;
    bool allow_seconds = false;
    bool allow_aliases = false;
    int max_iterations = 1000;
};

struct BatchResult {
    std::size_t index = 0;
    bool ok = false;
    bool has_valid = false;
    bool valid = false;
    bool has_matched = false;
    bool matched = false;
    std::string description;
    std::vector<std::string> timestamps;
    std::string error_code;
    std::string error_message;
};

BatchResult execute_batch_task(const BatchTask& task, std::size_t index);
std::vector<BatchResult> batch_evaluate_sequential(const std::vector<BatchTask>& tasks);
std::vector<BatchResult> batch_evaluate_parallel(const std::vector<BatchTask>& tasks, std::size_t num_threads = 0);

// Baseline (unoptimized) implementation for fair benchmarking
namespace baseline {
ParsedCron parse(std::string_view expression, const ParseOptions& options = {});
bool is_valid(std::string_view expression, const ParseOptions& options = {});
bool is_match_ms(std::string_view expression, std::int64_t utc_ms, const CronOptions& options = {});
std::int64_t next_run_ms(std::string_view expression, const CronOptions& options = {});
std::int64_t previous_run_ms(std::string_view expression, const CronOptions& options = {});
std::vector<std::int64_t> next_runs_ms(std::string_view expression, int count, const CronOptions& options = {});
std::vector<std::int64_t> previous_runs_ms(std::string_view expression, int count, const CronOptions& options = {});
} // namespace baseline

} // namespace chronobench
