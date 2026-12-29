#include "chronobench/cron.hpp"
#include <iostream>

int main() {
    auto compiled = chronobench::compile("0 9 * * mon-fri");
    auto from = chronobench::parse_iso_timestamp_ms("2026-03-15T14:30:00Z");
    std::cout << "Description: " << compiled->describe() << "\n";
    for (auto ts : compiled->next_runs_ms(3, from, "America/New_York")) {
        std::cout << "Next (NY): " << chronobench::format_utc_iso_ms(ts) << "\n";
    }
    auto stats = chronobench::get_cache_stats();
    std::cout << "Cache size=" << stats.size << " hits=" << stats.hits << " misses=" << stats.misses << "\n";
    return 0;
}
