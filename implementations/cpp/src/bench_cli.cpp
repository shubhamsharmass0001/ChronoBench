#include "chronobench/cron.hpp"

#include <algorithm>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <string>
#include <vector>

namespace {

struct BenchResult {
    std::string name;
    int count = 0;
    double total_ms = 0.0;
    double throughput_ops_s = 0.0;
    double avg_us = 0.0;
    double p50_us = 0.0;
    double p95_us = 0.0;
    double p99_us = 0.0;
    double cache_hit_rate = 0.0;
};

template <typename Fn>
BenchResult measure(const std::string& name, int count, int warmup, Fn&& fn, double cache_hit_rate = 0.0) {
    for (int i = 0; i < warmup; ++i) fn(i);
    std::vector<double> samples;
    samples.reserve(static_cast<std::size_t>(std::min(count, 20000)));
    const int sample_stride = std::max(1, count / 20000);

    const auto t_start = std::chrono::steady_clock::now();
    for (int i = 0; i < count; ++i) {
        if (i % sample_stride == 0) {
            const auto s0 = std::chrono::steady_clock::now();
            fn(i);
            const auto s1 = std::chrono::steady_clock::now();
            samples.push_back(std::chrono::duration<double, std::micro>(s1 - s0).count());
        } else {
            fn(i);
        }
    }
    const auto t_end = std::chrono::steady_clock::now();
    const double total_ms = std::chrono::duration<double, std::milli>(t_end - t_start).count();
    std::sort(samples.begin(), samples.end());
    auto pct = [&](double p) -> double {
        if (samples.empty()) return 0.0;
        const std::size_t idx = std::min(samples.size() - 1, static_cast<std::size_t>(p * static_cast<double>(samples.size() - 1)));
        return samples[idx];
    };
    return BenchResult{
        .name = name,
        .count = count,
        .total_ms = total_ms,
        .throughput_ops_s = total_ms > 0.0 ? (static_cast<double>(count) / (total_ms / 1000.0)) : 0.0,
        .avg_us = (total_ms * 1000.0) / static_cast<double>(count),
        .p50_us = pct(0.50),
        .p95_us = pct(0.95),
        .p99_us = pct(0.99),
        .cache_hit_rate = cache_hit_rate,
    };
}

void print_result(const BenchResult& r, bool comma) {
    std::cout << "  {\"benchmark\":\"" << r.name
              << "\",\"count\":" << r.count
              << ",\"total_ms\":" << std::fixed << std::setprecision(3) << r.total_ms
              << ",\"throughput_ops_s\":" << std::setprecision(1) << r.throughput_ops_s
              << ",\"avg_us\":" << std::setprecision(4) << r.avg_us
              << ",\"p50_us\":" << r.p50_us
              << ",\"p95_us\":" << r.p95_us
              << ",\"p99_us\":" << r.p99_us
              << ",\"cache_hit_rate\":" << r.cache_hit_rate
              << "}" << (comma ? ",\n" : "\n");
}

} // namespace

int main(int argc, char** argv) {
    int count = 10000;
    std::string mode = "both";
    for (int i = 1; i < argc; ++i) {
        std::string_view a(argv[i]);
        if (a == "--count" && i + 1 < argc) count = std::stoi(argv[++i]);
        else if (a == "--mode" && i + 1 < argc) mode = argv[++i];
    }

    const std::vector<std::string> exprs = {
        "* * * * *",
        "*/5 * * * *",
        "0 9 * * 1-5",
        "0,15,30,45 9-17 * * mon-fri",
        "30 2 15 jan,jun,dec *",
        "0 0 29 2 *",
        "0 12 31 * *",
        "*/15 */6 * * *",
        "0 0 1 1 *",
        "5 4 * * sun",
    };
    const std::int64_t ref_ms = chronobench::parse_iso_timestamp_ms("2026-03-15T14:30:00Z");
    const std::string tz_ny = "America/New_York";
    volatile std::int64_t sink = 0;

    std::vector<BenchResult> results;
    const int warmup = std::min(500, std::max(50, count / 20));

    if (mode == "baseline" || mode == "both") {
        results.push_back(measure("cpp_baseline_parse", count, warmup, [&](int i) {
            auto p = chronobench::baseline::parse(exprs[static_cast<std::size_t>(i) % exprs.size()]);
            sink += static_cast<std::int64_t>(p.minute.size());
        }));
        results.push_back(measure("cpp_baseline_next_utc", count, warmup, [&](int i) {
            chronobench::CronOptions co;
            co.from_ms = ref_ms;
            sink += chronobench::baseline::next_run_ms(exprs[static_cast<std::size_t>(i) % exprs.size()], co);
        }));
        const int tz_count = std::min(count, 20000);
        results.push_back(measure("cpp_baseline_next_tz", tz_count, std::min(100, warmup), [&](int i) {
            chronobench::CronOptions co;
            co.from_ms = ref_ms;
            co.timezone = tz_ny;
            sink += chronobench::baseline::next_run_ms(exprs[static_cast<std::size_t>(i) % exprs.size()], co);
        }));
    }

    if (mode == "optimized" || mode == "both") {
        chronobench::clear_cache();
        results.push_back(measure("cpp_opt_parse_nocache", count, warmup, [&](int i) {
            auto c = chronobench::compile(exprs[static_cast<std::size_t>(i) % exprs.size()], {}, false);
            sink += static_cast<std::int64_t>(c->minute_mask() & 1ULL);
        }));

        chronobench::clear_cache();
        auto r_parse_cached = measure("cpp_opt_parse_cached", count, 0, [&](int i) {
            auto c = chronobench::compile(exprs[static_cast<std::size_t>(i) % exprs.size()], {}, true);
            sink += static_cast<std::int64_t>(c->minute_mask() & 1ULL);
        });
        r_parse_cached.cache_hit_rate = chronobench::get_cache_stats().hit_rate;
        results.push_back(r_parse_cached);

        auto precompiled = chronobench::compile("0,15,30,45 9-17 * * mon-fri");
        results.push_back(measure("cpp_opt_next_compiled_utc", count, warmup, [&](int) {
            sink += precompiled->next_from_ms(ref_ms);
        }));

        chronobench::clear_cache();
        results.push_back(measure("cpp_opt_next_utc", count, warmup, [&](int i) {
            chronobench::CronOptions co;
            co.from_ms = ref_ms;
            sink += chronobench::next_run_ms(exprs[static_cast<std::size_t>(i) % exprs.size()], co);
        }));
        results.back().cache_hit_rate = chronobench::get_cache_stats().hit_rate;

        const int tz_count = std::min(count, 20000);
        results.push_back(measure("cpp_opt_next_tz", tz_count, std::min(100, warmup), [&](int i) {
            chronobench::CronOptions co;
            co.from_ms = ref_ms;
            co.timezone = tz_ny;
            sink += chronobench::next_run_ms(exprs[static_cast<std::size_t>(i) % exprs.size()], co);
        }));

        // Parallel vs sequential batch
        const int batch_n = std::min(count, 10000);
        std::vector<chronobench::BatchTask> tasks;
        tasks.reserve(static_cast<std::size_t>(batch_n));
        for (int i = 0; i < batch_n; ++i) {
            tasks.push_back(chronobench::BatchTask{
                .expression = exprs[static_cast<std::size_t>(i) % exprs.size()],
                .operation = "next",
                .timestamp = "2026-03-15T14:30:00Z",
                .timezone = tz_ny,
            });
        }
        const auto s0 = std::chrono::steady_clock::now();
        auto seq_res = chronobench::batch_evaluate_sequential(tasks);
        const auto s1 = std::chrono::steady_clock::now();
        auto par_res = chronobench::batch_evaluate_parallel(tasks, 4);
        const auto s2 = std::chrono::steady_clock::now();
        sink += static_cast<std::int64_t>(seq_res.size() + par_res.size());
        const double seq_ms = std::chrono::duration<double, std::milli>(s1 - s0).count();
        const double par_ms = std::chrono::duration<double, std::milli>(s2 - s1).count();
        results.push_back(BenchResult{
            .name = "cpp_batch_seq_tz",
            .count = batch_n,
            .total_ms = seq_ms,
            .throughput_ops_s = seq_ms > 0 ? static_cast<double>(batch_n) / (seq_ms / 1000.0) : 0.0,
            .avg_us = (seq_ms * 1000.0) / static_cast<double>(batch_n),
        });
        results.push_back(BenchResult{
            .name = "cpp_batch_par4_tz",
            .count = batch_n,
            .total_ms = par_ms,
            .throughput_ops_s = par_ms > 0 ? static_cast<double>(batch_n) / (par_ms / 1000.0) : 0.0,
            .avg_us = (par_ms * 1000.0) / static_cast<double>(batch_n),
        });
    }

    (void)sink;
    std::cout << "[\n";
    for (std::size_t i = 0; i < results.size(); ++i) {
        print_result(results[i], i + 1 < results.size());
    }
    std::cout << "]\n";
    return 0;
}
