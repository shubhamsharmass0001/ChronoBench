#include "chronobench/cron.hpp"

#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef CHRONOBENCH_USE_GTEST
#include <gtest/gtest.h>
#else
// Lightweight GoogleTest-compatible standalone runner for offline toolchains
namespace mini_gtest {
struct TestCase { std::string name; void (*fn)(); };
inline std::vector<TestCase>& registry() { static std::vector<TestCase> r; return r; }
inline int failures = 0;
inline int checks = 0;
inline bool current_failed = false;
struct Registrar {
    Registrar(const char* suite, const char* name, void (*fn)()) {
        registry().push_back({std::string(suite) + "." + name, fn});
    }
};
} // namespace mini_gtest

#define TEST(suite, name) \
    static void test_##suite##_##name(); \
    static mini_gtest::Registrar reg_##suite##_##name(#suite, #name, &test_##suite##_##name); \
    static void test_##suite##_##name()

#define EXPECT_TRUE(cond) do { ++mini_gtest::checks; if (!(cond)) { mini_gtest::current_failed = true; std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << ": " #cond "\n"; } } while (0)
#define EXPECT_FALSE(cond) EXPECT_TRUE(!(cond))
#define EXPECT_EQ(a, b) do { ++mini_gtest::checks; auto _va = (a); auto _vb = (b); if (!(_va == _vb)) { mini_gtest::current_failed = true; std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << ": " #a " != " #b "\n"; } } while (0)
#define EXPECT_LT(a, b) do { ++mini_gtest::checks; if (!((a) < (b))) { mini_gtest::current_failed = true; std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << ": " #a " < " #b "\n"; } } while (0)
#define EXPECT_GT(a, b) do { ++mini_gtest::checks; if (!((a) > (b))) { mini_gtest::current_failed = true; std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << ": " #a " > " #b "\n"; } } while (0)
#define EXPECT_THROW(stmt, exc_type) do { ++mini_gtest::checks; bool _threw = false; try { stmt; } catch (const exc_type&) { _threw = true; } if (!_threw) { mini_gtest::current_failed = true; std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << ": expected " #exc_type "\n"; } } while (0)
#define EXPECT_NO_THROW(stmt) do { ++mini_gtest::checks; try { stmt; } catch (const std::exception& _e) { mini_gtest::current_failed = true; std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << ": unexpected throw: " << _e.what() << "\n"; } } while (0)
#endif

using namespace chronobench;

TEST(Parser, WildcardsAndValues) {
    auto p = parse("* * * * *");
    EXPECT_EQ(p.minute.size(), 60u);
    EXPECT_EQ(p.hour.size(), 24u);
    EXPECT_EQ(p.day.size(), 31u);
    EXPECT_EQ(p.month.size(), 12u);
    EXPECT_EQ(p.weekday.size(), 7u);
    EXPECT_TRUE(p.day_is_wildcard);
    EXPECT_TRUE(p.weekday_is_wildcard);

    auto p2 = parse("30 9 15 6 1");
    EXPECT_EQ(p2.minute, (std::vector<int>{30}));
    EXPECT_EQ(p2.month, (std::vector<int>{5}));
    EXPECT_FALSE(p2.day_is_wildcard);
}

TEST(Parser, NamesAndWeekdayPromotion) {
    EXPECT_EQ(parse("0 0 * * MON-SUN").weekday, (std::vector<int>{0, 1, 2, 3, 4, 5, 6}));
    EXPECT_EQ(parse("0 0 * * sat-sun").weekday, (std::vector<int>{0, 6}));
    EXPECT_EQ(parse("0 0 * * sun-sun").weekday, (std::vector<int>{0}));
    EXPECT_EQ(parse("0 0 * * SUN-MON").weekday, (std::vector<int>{0, 1}));
    EXPECT_EQ(parse("0 0 * * mon-sun/2").weekday, (std::vector<int>{0, 1, 3, 5}));
    EXPECT_EQ(parse("0 0 * */MAR *").month, (std::vector<int>{0, 3, 6, 9}));
    EXPECT_THROW(parse("* * * * 6-0"), CronError);
    EXPECT_THROW(parse("* * * * FRI-TUE"), CronError);
    EXPECT_THROW(parse("* * * * */SUN"), CronError);
}

TEST(Parser, ErrorPrecedenceAndOverflow) {
    EXPECT_THROW(parse(""), CronError);
    try {
        (void)parse("60 0 1 1");
        EXPECT_TRUE(false);
    } catch (const CronError& e) {
        EXPECT_EQ(e.code(), "INVALID_FIELD_COUNT");
    }
    try {
        (void)parse("99999999999999999999 * * * *");
        EXPECT_TRUE(false);
    } catch (const CronError& e) {
        EXPECT_EQ(e.code(), "INVALID_MINUTE");
    }
    EXPECT_THROW(parse("0 0 31 2 *"), CronError);
    EXPECT_NO_THROW(parse("0 0 31 2 1")); // OR semantics
    EXPECT_NO_THROW(parse("0 0 29 2 *"));
    EXPECT_THROW(parse("0 0\xc2\xa0" "0 1 0"), CronError); // NBSP rejected
    EXPECT_THROW(parse("*/0 * * * *"), CronError);
}

TEST(Parser, ExtensionsSecondsAndAliases) {
    ParseOptions opts{.allow_seconds = true, .allow_aliases = true};
    auto p6 = parse("*/15 0 9 * * mon-fri", opts);
    EXPECT_TRUE(p6.has_seconds);
    EXPECT_EQ(p6.second, (std::vector<int>{0, 15, 30, 45}));
    EXPECT_EQ(parse("@daily", opts).hour, (std::vector<int>{0}));
    EXPECT_EQ(parse("@every_second", opts).second.size(), 60u);
    EXPECT_THROW(parse("@daily"), CronError);
}

TEST(Scheduler, NextPrevAndLeapYears) {
    auto from = parse_iso_timestamp_ms("2026-03-15T14:30:00Z");
    EXPECT_EQ(format_utc_iso_ms(next_run_ms("0 15 * * *", {.from_ms = from})), "2026-03-15T15:00:00.000Z");
    EXPECT_EQ(format_utc_iso_ms(previous_run_ms("0 9 * * *", {.from_ms = from})), "2026-03-15T09:00:00.000Z");

    // Leap year Feb 29
    auto leap_from = parse_iso_timestamp_ms("2026-03-01T00:00:00Z");
    EXPECT_EQ(format_utc_iso_ms(next_run_ms("0 9 29 2 *", {.from_ms = leap_from})), "2028-02-29T09:00:00.000Z");

    // Century non-leap year 2100
    auto c_from = parse_iso_timestamp_ms("2096-03-01T00:00:00Z");
    EXPECT_EQ(format_utc_iso_ms(next_run_ms("0 9 29 2 *", {.from_ms = c_from})), "2104-02-29T09:00:00.000Z");

    // Year transition
    auto nye = parse_iso_timestamp_ms("2026-12-31T23:59:30Z");
    EXPECT_EQ(format_utc_iso_ms(next_run_ms("0 0 1 1 *", {.from_ms = nye})), "2027-01-01T00:00:00.000Z");
    EXPECT_EQ(format_utc_iso_ms(previous_run_ms("59 23 31 12 *", {.from_ms = nye})), "2026-12-31T23:59:00.000Z");
}

TEST(Scheduler, TimezonesAndDST) {
    // Half-hour and 45-min offsets
    auto t1 = parse_iso_timestamp_ms("2026-03-15T00:00:00Z");
    EXPECT_EQ(format_utc_iso_ms(wall_clock_ms_cached(t1, "Asia/Kolkata")), "2026-03-15T05:30:00.000Z");
    EXPECT_EQ(format_utc_iso_ms(wall_clock_ms_cached(t1, "Asia/Kathmandu")), "2026-03-15T05:45:00.000Z");

    // DST fall-back first pass (London)
    auto lon_from = parse_iso_timestamp_ms("2025-10-26T00:00:00Z");
    EXPECT_EQ(format_utc_iso_ms(next_run_ms("30 1 * * *", {.timezone = "Europe/London", .from_ms = lon_from})),
              "2025-10-26T00:30:00.000Z");

    // DST fall-back second pass when inside overlap (America/New_York)
    auto ny_mid = parse_iso_timestamp_ms("2026-11-01T06:00:00Z");
    EXPECT_EQ(format_utc_iso_ms(next_run_ms("30 1 * * *", {.timezone = "America/New_York", .from_ms = ny_mid})),
              "2026-11-01T06:30:00.000Z");

    // DST spring-forward gap (America/New_York 2026-03-08 02:30 -> 03:30 EDT = 07:30Z)
    auto ny_pre = parse_iso_timestamp_ms("2026-03-08T06:00:00Z");
    EXPECT_EQ(format_utc_iso_ms(next_run_ms("30 2 * * *", {.timezone = "America/New_York", .from_ms = ny_pre})),
              "2026-03-08T07:30:00.000Z");

    // Invalid timezone
    EXPECT_THROW((void)next_run_ms("0 9 * * *", {.timezone = "Mars/Colony", .from_ms = t1}), CronError);
}

TEST(Scheduler, CacheSearchLimitAndBatch) {
    clear_cache();
    configure_cache(2);
    EXPECT_TRUE(is_valid("0 9 * * *"));
    EXPECT_TRUE(is_valid("0 9 * * *"));
    EXPECT_TRUE(is_valid("0 10 * * *"));
    EXPECT_TRUE(is_valid("0 11 * * *"));
    auto st = get_cache_stats();
    EXPECT_EQ(st.size, 2u);
    EXPECT_EQ(st.hits, 1u);
    EXPECT_EQ(st.evictions, 1u);
    configure_cache(1024);

    // Option-aware cache key
    clear_cache();
    EXPECT_TRUE(is_valid("@daily", {.allow_aliases = true}));
    EXPECT_FALSE(is_valid("@daily", {.allow_aliases = false}));

    // Search exhaustion
    auto from = parse_iso_timestamp_ms("2026-03-01T00:00:00Z");
    try {
        (void)next_run_ms("0 0 29 2 *", {.from_ms = from, .max_iterations = 2});
        EXPECT_TRUE(false);
    } catch (const CronError& e) {
        EXPECT_EQ(e.code(), "SEARCH_EXHAUSTED");
    }

    // Parallel batch preserves deterministic ordering
    std::vector<BatchTask> tasks;
    for (int i = 0; i < 400; ++i) {
        tasks.push_back(BatchTask{
            .expression = (i % 2 == 0) ? "*/5 * * * *" : "0 9 * * 1-5",
            .operation = "next",
            .timestamp = "2026-03-15T14:30:00Z",
            .timezone = "UTC",
        });
    }
    auto seq = batch_evaluate_sequential(tasks);
    auto par = batch_evaluate_parallel(tasks, 4);
    EXPECT_EQ(seq.size(), par.size());
    for (std::size_t i = 0; i < seq.size(); ++i) {
        EXPECT_EQ(seq[i].index, par[i].index);
        EXPECT_EQ(seq[i].ok, par[i].ok);
        EXPECT_EQ(seq[i].timestamps, par[i].timestamps);
    }
}

TEST(Scheduler, BaselineMatchesOptimizedAndPropertyChecks) {
    const std::vector<std::string> exprs = {
        "* * * * *", "*/15 * * * *", "0 9 * * 1-5", "0,30 8-18 * * *",
        "0 0 31 * *", "0 0 29 2 *", "0 0 15 1,6,12 1",
    };
    auto from = parse_iso_timestamp_ms("2026-01-15T12:34:56Z");
    for (const auto& expr : exprs) {
        auto opt_next = next_runs_ms(expr, 10, {.from_ms = from});
        auto bl_next = baseline::next_runs_ms(expr, 10, {.from_ms = from});
        EXPECT_EQ(opt_next, bl_next);
        auto compiled = compile(expr);
        for (std::size_t i = 0; i < opt_next.size(); ++i) {
            EXPECT_TRUE(compiled->is_match_ms(opt_next[i]));
            if (i > 0) EXPECT_GT(opt_next[i], opt_next[i - 1]);
        }
        auto opt_prev = previous_runs_ms(expr, 10, {.from_ms = from});
        auto bl_prev = baseline::previous_runs_ms(expr, 10, {.from_ms = from});
        EXPECT_EQ(opt_prev, bl_prev);
        for (std::size_t i = 0; i < opt_prev.size(); ++i) {
            EXPECT_TRUE(compiled->is_match_ms(opt_prev[i]));
            if (i > 0) EXPECT_LT(opt_prev[i], opt_prev[i - 1]);
        }
    }
}

#ifndef CHRONOBENCH_USE_GTEST
int main() {
    int passed = 0;
    for (const auto& tc : mini_gtest::registry()) {
        mini_gtest::current_failed = false;
        try {
            tc.fn();
        } catch (const std::exception& e) {
            mini_gtest::current_failed = true;
            std::cerr << "EXCEPTION in " << tc.name << ": " << e.what() << "\n";
        }
        if (mini_gtest::current_failed) {
            ++mini_gtest::failures;
            std::cout << "[  FAILED  ] " << tc.name << "\n";
        } else {
            ++passed;
            std::cout << "[       OK ] " << tc.name << "\n";
        }
    }
    std::cout << "Passed: " << passed << ", Failed: " << mini_gtest::failures
              << ", Checks: " << mini_gtest::checks << "\n";
    return mini_gtest::failures == 0 ? 0 : 1;
}
#endif
