#include "chronobench/cron.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <limits>
#include <sstream>
#include <thread>

namespace chronobench {
namespace {

constexpr std::int64_t kDayMs = 86'400'000LL;
constexpr std::int64_t kMaxSafeInt = 1'000'000'000LL;
constexpr std::array<int, 12> kDaysInMonth = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
constexpr std::array<int, 12> kMaxDaysPerMonth = {31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};

constexpr std::array<std::string_view, 12> kMonthNamesLong = {
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
};
constexpr std::array<std::string_view, 7> kWeekdayNamesLong = {
    "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"
};

bool is_ascii_ws(char c) noexcept {
    const auto uc = static_cast<unsigned char>(c);
    return uc == 32 || (uc >= 9 && uc <= 13);
}

bool is_name_char(char c) noexcept {
    const auto uc = static_cast<unsigned char>(c);
    return (uc >= 'A' && uc <= 'Z') || (uc >= 'a' && uc <= 'z');
}

bool is_ascii_digit(char c) noexcept {
    return c >= '0' && c <= '9';
}

std::string to_lower_ascii(std::string_view s) {
    std::string out(s);
    for (char& c : out) {
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    }
    return out;
}

std::int64_t floor_div(std::int64_t a, std::int64_t b) noexcept {
    std::int64_t q = a / b;
    std::int64_t r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) --q;
    return q;
}

std::int64_t floor_mod(std::int64_t a, std::int64_t b) noexcept {
    std::int64_t r = a % b;
    if (r < 0) r += b;
    return r;
}

int lookup_month_name(std::string_view s) {
    const std::string low = to_lower_ascii(s);
    if (low == "jan") return 1;
    if (low == "feb") return 2;
    if (low == "mar") return 3;
    if (low == "apr") return 4;
    if (low == "may") return 5;
    if (low == "jun") return 6;
    if (low == "jul") return 7;
    if (low == "aug") return 8;
    if (low == "sep") return 9;
    if (low == "oct") return 10;
    if (low == "nov") return 11;
    if (low == "dec") return 12;
    return -1;
}

int lookup_weekday_name(std::string_view s) {
    const std::string low = to_lower_ascii(s);
    if (low == "sun") return 0;
    if (low == "mon") return 1;
    if (low == "tue") return 2;
    if (low == "wed") return 3;
    if (low == "thu") return 4;
    if (low == "fri") return 5;
    if (low == "sat") return 6;
    return -1;
}

struct AliasDef {
    std::string_view expr;
    bool requires_seconds;
};

std::optional<AliasDef> lookup_alias(std::string_view key) {
    const std::string low = to_lower_ascii(key);
    if (low == "@yearly" || low == "@annually") return AliasDef{"0 0 1 1 *", false};
    if (low == "@monthly") return AliasDef{"0 0 1 * *", false};
    if (low == "@weekly") return AliasDef{"0 0 * * 0", false};
    if (low == "@daily" || low == "@midnight") return AliasDef{"0 0 * * *", false};
    if (low == "@hourly") return AliasDef{"0 * * * *", false};
    if (low == "@every_minute") return AliasDef{"* * * * *", false};
    if (low == "@every_second") return AliasDef{"* * * * * *", true};
    return std::nullopt;
}

std::vector<int> range_vec(int lo, int hi) {
    std::vector<int> v;
    v.reserve(static_cast<std::size_t>(hi - lo + 1));
    for (int i = lo; i <= hi; ++i) v.push_back(i);
    return v;
}

bool parse_safe_uint(std::string_view s, std::size_t& idx, std::int64_t& out) noexcept {
    const std::size_t start = idx;
    std::int64_t val = 0;
    while (idx < s.size() && is_ascii_digit(s[idx])) {
        const int d = s[idx] - '0';
        if (val > kMaxSafeInt) {
            while (idx < s.size() && is_ascii_digit(s[idx])) ++idx;
            out = kMaxSafeInt + 1;
            return true;
        }
        val = val * 10 + d;
        ++idx;
    }
    if (idx == start) return false;
    out = val;
    return true;
}

std::optional<std::vector<int>> parse_field_token(
    std::string_view s,
    int min_val,
    int max_val,
    int (*name_fn)(std::string_view)) {
    std::vector<int> values;
    int prev = -1;
    bool needs_sort = false;
    std::size_t i = 0;
    const std::size_t hi = s.size();

    while (i < hi) {
        bool is_star = false;
        bool is_range = false;
        std::int64_t start = -1;
        std::int64_t end = -1;

        if (s[i] == '*') {
            is_star = true;
            start = min_val;
            end = max_val;
            ++i;
        } else {
            const std::size_t start_pos = i;
            if (is_ascii_digit(s[i])) {
                if (!parse_safe_uint(s, i, start)) return std::nullopt;
            } else if (is_name_char(s[i])) {
                const std::size_t ns = i;
                while (i < hi && is_name_char(s[i])) ++i;
                start = name_fn ? name_fn(s.substr(ns, i - ns)) : -1;
            } else {
                return std::nullopt;
            }
            if (start < 0) return std::nullopt;

            if (i < hi && s[i] == '-') {
                is_range = true;
                ++i;
                if (i >= hi) return std::nullopt;
                const std::size_t end_pos = i;
                if (is_ascii_digit(s[i])) {
                    if (!parse_safe_uint(s, i, end)) return std::nullopt;
                } else if (is_name_char(s[i])) {
                    const std::size_t ns = i;
                    while (i < hi && is_name_char(s[i])) ++i;
                    end = name_fn ? name_fn(s.substr(ns, i - ns)) : -1;
                } else {
                    return std::nullopt;
                }
                if (end < 0) return std::nullopt;

                if (max_val == 7) {
                    if (end == 0 && is_name_char(s[end_pos])) end = 7;
                    if (start == 0 && is_name_char(s[start_pos])) start = (end == 7) ? 7 : 0;
                }
                if (start > end || start < min_val || end > max_val) return std::nullopt;
            } else {
                end = start;
                if (start < min_val || start > max_val) return std::nullopt;
            }
        }

        std::int64_t step = 1;
        bool has_step = false;
        if (i < hi && s[i] == '/') {
            has_step = true;
            ++i;
            if (i >= hi) return std::nullopt;
            if (is_ascii_digit(s[i])) {
                if (!parse_safe_uint(s, i, step)) return std::nullopt;
            } else if (is_name_char(s[i])) {
                const std::size_t ns = i;
                while (i < hi && is_name_char(s[i])) ++i;
                step = name_fn ? name_fn(s.substr(ns, i - ns)) : -1;
            } else {
                return std::nullopt;
            }
            if (step <= 0) return std::nullopt;
            if (!is_star && !is_range) end = max_val;
        }

        if (has_step || is_star || is_range) {
            for (std::int64_t v = start; v <= end; v += step) {
                const int iv = static_cast<int>(v);
                if (iv <= prev) needs_sort = true;
                prev = iv;
                values.push_back(iv);
            }
        } else {
            const int iv = static_cast<int>(start);
            if (iv <= prev) needs_sort = true;
            prev = iv;
            values.push_back(iv);
        }

        if (i < hi) {
            if (s[i] == ',') {
                ++i;
                if (i >= hi) return std::nullopt;
            } else {
                return std::nullopt;
            }
        }
    }

    if (values.empty()) return std::nullopt;
    if (needs_sort) {
        std::sort(values.begin(), values.end());
        values.erase(std::unique(values.begin(), values.end()), values.end());
    }
    return values;
}

std::vector<int> normalize_weekday(std::vector<int> raw) {
    bool has_seven = false;
    for (int v : raw) if (v == 7) has_seven = true;
    if (!has_seven) return raw;
    for (int& v : raw) if (v == 7) v = 0;
    std::sort(raw.begin(), raw.end());
    raw.erase(std::unique(raw.begin(), raw.end()), raw.end());
    return raw;
}

bool has_valid_day_month(const ParsedCron& p) noexcept {
    if (p.day_is_wildcard || p.month.size() == 12 || !p.weekday_is_wildcard) return true;
    for (int m : p.month) {
        const int max_d = kMaxDaysPerMonth[static_cast<std::size_t>(m)];
        for (int d : p.day) {
            if (d <= max_d) return true;
        }
    }
    return false;
}

std::vector<std::string_view> scan_tokens(std::string_view s) {
    std::vector<std::string_view> tokens;
    std::size_t i = 0;
    const std::size_t n = s.size();
    while (i < n) {
        while (i < n && is_ascii_ws(s[i])) ++i;
        if (i >= n) break;
        const std::size_t lo = i;
        while (i < n && !is_ascii_ws(s[i])) ++i;
        tokens.push_back(s.substr(lo, i - lo));
    }
    return tokens;
}

std::uint64_t build_mask64(const std::vector<int>& vals) noexcept {
    std::uint64_t m = 0;
    for (int v : vals) m |= (1ULL << v);
    return m;
}

std::uint32_t build_mask32(const std::vector<int>& vals) noexcept {
    std::uint32_t m = 0;
    for (int v : vals) m |= (1U << v);
    return m;
}

int next_bit64(std::uint64_t mask, int target, int max_val) noexcept {
    if (target < 0) target = 0;
    if (target > max_val) return -1;
    const std::uint64_t shifted = mask >> target;
    if (shifted == 0) return -1;
    const int res = target + std::countr_zero(shifted);
    return res <= max_val ? res : -1;
}

int prev_bit64(std::uint64_t mask, int target) noexcept {
    if (target < 0) return -1;
    if (target > 63) target = 63;
    const std::uint64_t keep = (target == 63) ? ~std::uint64_t{0} : ((1ULL << (target + 1)) - 1ULL);
    const std::uint64_t masked = mask & keep;
    if (masked == 0) return -1;
    return 63 - std::countl_zero(masked);
}

int next_bit32(std::uint32_t mask, int target, int max_val) noexcept {
    if (target < 0) target = 0;
    if (target > max_val) return -1;
    const std::uint32_t shifted = mask >> target;
    if (shifted == 0) return -1;
    const int res = target + std::countr_zero(shifted);
    return res <= max_val ? res : -1;
}

int prev_bit32(std::uint32_t mask, int target) noexcept {
    if (target < 0) return -1;
    if (target > 31) target = 31;
    const std::uint32_t keep = (target == 31) ? ~std::uint32_t{0} : ((1U << (target + 1)) - 1U);
    const std::uint32_t masked = mask & keep;
    if (masked == 0) return -1;
    return 31 - std::countl_zero(masked);
}

// Timezone cache guarded by mutex
struct TzCacheState {
    std::mutex mu;
    std::unordered_map<std::string, const std::chrono::time_zone*> zones;
};

TzCacheState& tz_cache() {
    static TzCacheState state;
    return state;
}

std::string trim_ascii(std::string_view s) {
    std::size_t b = 0;
    std::size_t e = s.size();
    while (b < e && is_ascii_ws(s[b])) ++b;
    while (e > b && is_ascii_ws(s[e - 1])) --e;
    return std::string(s.substr(b, e - b));
}

const std::chrono::time_zone* locate_zone_checked(std::string_view tz) {
    if (trim_ascii(tz).empty()) {
        throw CronError("INVALID_TIMEZONE", "Invalid timezone: \"" + std::string(tz) + "\"");
    }
    try {
        return std::chrono::locate_zone(tz);
    } catch (...) {
        throw CronError("INVALID_TIMEZONE", "Invalid timezone: \"" + std::string(tz) + "\"");
    }
}

const std::chrono::time_zone* get_zone_cached(std::string_view tz) {
    auto& state = tz_cache();
    std::string key(tz);
    {
        std::lock_guard lock(state.mu);
        if (auto it = state.zones.find(key); it != state.zones.end()) return it->second;
    }
    const auto* zone = locate_zone_checked(tz);
    {
        std::lock_guard lock(state.mu);
        if (state.zones.size() >= 256) state.zones.clear();
        state.zones.emplace(std::move(key), zone);
    }
    return zone;
}

std::int64_t wall_ms_with_zone(std::int64_t utc_ms, const std::chrono::time_zone* zone) {
    const auto sys_s = std::chrono::sys_seconds{std::chrono::seconds{floor_div(utc_ms, 1000)}};
    const auto info = zone->get_info(sys_s);
    const auto local_s = sys_s.time_since_epoch() + info.offset;
    return std::chrono::duration_cast<std::chrono::seconds>(local_s).count() * 1000LL;
}

std::int64_t local_to_utc_with_zone(std::int64_t target_wall_ms, const std::chrono::time_zone* zone) {
    const auto local_s = std::chrono::local_seconds{std::chrono::seconds{floor_div(target_wall_ms, 1000)}};
    const auto li = zone->get_info(local_s);
    if (li.result == std::chrono::local_info::unique) {
        const auto sys_s = local_s.time_since_epoch() - li.first.offset;
        return sys_s.count() * 1000LL;
    }
    if (li.result == std::chrono::local_info::ambiguous) {
        // Primary rule: FIRST (earliest) UTC pass
        const auto sys_s = local_s.time_since_epoch() - li.first.offset;
        return sys_s.count() * 1000LL;
    }
    // nonexistent (DST spring-forward gap): advance +1h (or +30m for half-hour DST like Lord Howe)
    for (std::int64_t jump_sec : {3600LL, 1800LL}) {
        const auto shifted = local_s + std::chrono::seconds{jump_sec};
        const auto si = zone->get_info(shifted);
        if (si.result != std::chrono::local_info::nonexistent) {
            const auto sys_s = shifted.time_since_epoch() - si.first.offset;
            return sys_s.count() * 1000LL;
        }
    }
    // Fallback: post-transition offset
    const auto sys_s = local_s.time_since_epoch() - li.second.offset;
    return sys_s.count() * 1000LL;
}

std::int64_t tz_offset_minutes_zone(std::int64_t utc_ms, const std::chrono::time_zone* zone) {
    return (wall_ms_with_zone(utc_ms, zone) - utc_ms) / 60'000LL;
}

// Describe helpers
std::string format_string_list(const std::vector<std::string>& items) {
    if (items.empty()) return {};
    if (items.size() == 1) return items[0];
    if (items.size() == 2) return items[0] + " or " + items[1];
    std::string out;
    for (std::size_t i = 0; i < items.size() - 1; ++i) {
        out += items[i] + ", ";
    }
    out += "or " + items.back();
    return out;
}

std::optional<int> detect_step(const std::vector<int>& values, int min_v, int max_v) {
    if (values.size() < 2) return std::nullopt;
    const int step = values[1] - values[0];
    if (step <= 0) return std::nullopt;
    for (std::size_t i = 0; i + 1 < values.size(); ++i) {
        if (values[i + 1] - values[i] != step) return std::nullopt;
    }
    if (values[0] == min_v) {
        const int expected_last = min_v + ((max_v - min_v) / step) * step;
        if (values.back() == expected_last) return step;
    }
    return std::nullopt;
}

bool is_consecutive(const std::vector<int>& v) {
    if (v.size() < 2) return false;
    for (std::size_t i = 0; i + 1 < v.size(); ++i) {
        if (v[i + 1] - v[i] != 1) return false;
    }
    return true;
}

std::optional<int> detect_weekday_wrap(const std::vector<int>& wd) {
    if (wd.size() < 3) return std::nullopt;
    if (std::find(wd.begin(), wd.end(), 0) == wd.end()) return std::nullopt;
    std::vector<int> non_sun;
    for (int d : wd) if (d != 0) non_sun.push_back(d);
    if (non_sun.empty()) return std::nullopt;
    const int min_w = *std::min_element(non_sun.begin(), non_sun.end());
    if (min_w == 1) return std::nullopt;
    const int max_w = *std::max_element(non_sun.begin(), non_sun.end());
    if (wd.size() != static_cast<std::size_t>(max_w - min_w + 2)) return std::nullopt;
    for (int i = min_w; i <= max_w; ++i) {
        if (std::find(non_sun.begin(), non_sun.end(), i) == non_sun.end()) return std::nullopt;
    }
    return min_w;
}

std::string format_hour(int h) {
    if (h == 0) return "12 AM";
    if (h == 12) return "12 PM";
    return h < 12 ? (std::to_string(h) + " AM") : (std::to_string(h - 12) + " PM");
}

std::string format_time(int h, int m) {
    const int h12 = (h == 0) ? 12 : (h > 12 ? h - 12 : h);
    const std::string period = (h < 12) ? "AM" : "PM";
    char buf[16];
    std::snprintf(buf, sizeof(buf), "%d:%02d %s", h12, m, period.c_str());
    return std::string(buf);
}

std::string format_ordinal(int n) {
    if (n >= 11 && n <= 13) return std::to_string(n) + "th";
    const int rem = n % 10;
    const char* suf = (rem == 1) ? "st" : (rem == 2) ? "nd" : (rem == 3) ? "rd" : "th";
    return std::to_string(n) + suf;
}

CronLRUCache& default_cache() {
    static CronLRUCache cache(1024);
    return cache;
}

std::int64_t now_utc_ms() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(system_clock::now().time_since_epoch()).count();
}

} // namespace

bool is_leap_year(int year) noexcept {
    return (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0);
}

int get_days_in_month(int year, int month0) noexcept {
    if (month0 == 1 && is_leap_year(year)) return 29;
    return kDaysInMonth[static_cast<std::size_t>(month0)];
}

std::int64_t days_from_civil(int year, int month0, int day) noexcept {
    const int m = month0 + 1;
    const std::int64_t y = static_cast<std::int64_t>(m <= 2 ? year - 1 : year);
    const std::int64_t era = floor_div(y, 400);
    const std::int64_t yoe = y - era * 400;
    const std::int64_t mp = m > 2 ? m - 3 : m + 9;
    const std::int64_t doy = (153 * mp + 2) / 5 + day - 1;
    const std::int64_t doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

CivilDate civil_from_days(std::int64_t days) noexcept {
    const std::int64_t z = days + 719468;
    const std::int64_t era = floor_div(z, 146097);
    const std::int64_t doe = z - era * 146097;
    const std::int64_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    const std::int64_t y = yoe + era * 400;
    const std::int64_t doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const std::int64_t mp = (5 * doy + 2) / 153;
    const int day = static_cast<int>(doy - (153 * mp + 2) / 5 + 1);
    const int month0 = static_cast<int>(mp < 10 ? mp + 2 : mp - 10);
    const int year = static_cast<int>(y + (month0 < 2 ? 1 : 0));
    return CivilDate{year, month0, day};
}

int weekday_from_days(std::int64_t days) noexcept {
    return static_cast<int>(floor_mod(days + 4, 7));
}

bool is_zero_offset_timezone(std::string_view tz) noexcept {
    return tz == "UTC" || tz == "Etc/UTC" || tz == "GMT" || tz == "Etc/GMT";
}

void validate_timezone(std::string_view tz) {
    if (is_zero_offset_timezone(tz)) return;
    (void)get_zone_cached(tz);
}

void clear_timezone_cache() {
    auto& state = tz_cache();
    std::lock_guard lock(state.mu);
    state.zones.clear();
}

std::int64_t wall_clock_ms_cached(std::int64_t utc_ms, std::string_view tz) {
    if (is_zero_offset_timezone(tz)) return utc_ms;
    return wall_ms_with_zone(utc_ms, get_zone_cached(tz));
}

std::int64_t local_wall_to_utc_cached(std::int64_t target_wall_ms, std::string_view tz) {
    if (is_zero_offset_timezone(tz)) return target_wall_ms;
    return local_to_utc_with_zone(target_wall_ms, get_zone_cached(tz));
}

std::int64_t wall_clock_ms_baseline(std::int64_t utc_ms, std::string_view tz) {
    if (is_zero_offset_timezone(tz)) return utc_ms;
    return wall_ms_with_zone(utc_ms, locate_zone_checked(tz));
}

std::int64_t local_wall_to_utc_baseline(std::int64_t target_wall_ms, std::string_view tz) {
    if (is_zero_offset_timezone(tz)) return target_wall_ms;
    return local_to_utc_with_zone(target_wall_ms, locate_zone_checked(tz));
}

std::int64_t parse_iso_timestamp_ms(std::string_view iso) {
    std::string s = trim_ascii(iso);
    if (s.empty()) throw CronError("INVALID_TIMESTAMP", "Empty timestamp");

    std::size_t i = 0;
    bool neg_year = false;
    if (s[i] == '-') {
        neg_year = true;
        ++i;
    } else if (s[i] == '+') {
        ++i;
    }
    const std::size_t y_start = i;
    while (i < s.size() && is_ascii_digit(s[i])) ++i;
    if (i == y_start) throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
    int year = std::stoi(s.substr(y_start, i - y_start));
    if (neg_year) year = -year;

    auto read_2 = [&](int& out) -> bool {
        if (i + 2 > s.size() || !is_ascii_digit(s[i]) || !is_ascii_digit(s[i + 1])) return false;
        out = (s[i] - '0') * 10 + (s[i + 1] - '0');
        i += 2;
        return true;
    };

    int month = 1, day = 1, hour = 0, minute = 0, second = 0, ms = 0;
    if (i >= s.size() || s[i++] != '-' || !read_2(month) || month < 1 || month > 12)
        throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
    if (i >= s.size() || s[i++] != '-' || !read_2(day) || day < 1 || day > get_days_in_month(year, month - 1))
        throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);

    std::int64_t offset_ms = 0;
    if (i < s.size() && (s[i] == 'T' || s[i] == 't' || s[i] == ' ')) {
        ++i;
        if (!read_2(hour) || hour > 23) throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
        if (i >= s.size() || s[i++] != ':' || !read_2(minute) || minute > 59)
            throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
        if (i < s.size() && s[i] == ':') {
            ++i;
            if (!read_2(second) || second > 59) throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
        }
        if (i < s.size() && s[i] == '.') {
            ++i;
            int mult = 100;
            bool any = false;
            while (i < s.size() && is_ascii_digit(s[i])) {
                any = true;
                if (mult > 0) {
                    ms += (s[i] - '0') * mult;
                    mult /= 10;
                }
                ++i;
            }
            if (!any) throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
        }
        if (i < s.size()) {
            if (s[i] == 'Z' || s[i] == 'z') {
                ++i;
            } else if (s[i] == '+' || s[i] == '-') {
                const int sign = (s[i++] == '+') ? 1 : -1;
                int oh = 0, om = 0;
                if (!read_2(oh) || oh > 23) throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
                if (i < s.size() && s[i] == ':') ++i;
                if (!read_2(om) || om > 59) throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);
                offset_ms = sign * (static_cast<std::int64_t>(oh) * 3'600'000LL + om * 60'000LL);
            }
        }
    }
    if (i != s.size()) throw CronError("INVALID_TIMESTAMP", "Invalid timestamp: " + s);

    const std::int64_t days = days_from_civil(year, month - 1, day);
    const std::int64_t wall_ms = days * kDayMs + hour * 3'600'000LL + minute * 60'000LL + second * 1000LL + ms;
    return wall_ms - offset_ms;
}

std::string format_utc_iso_ms(std::int64_t utc_ms) {
    const std::int64_t days = floor_div(utc_ms, kDayMs);
    const std::int64_t tod_ms = utc_ms - days * kDayMs;
    const auto [year, month0, day] = civil_from_days(days);
    const int ms = static_cast<int>(tod_ms % 1000);
    const std::int64_t tod_s = tod_ms / 1000;
    const int sec = static_cast<int>(tod_s % 60);
    const int min = static_cast<int>((tod_s / 60) % 60);
    const int hour = static_cast<int>(tod_s / 3600);

    char buf[48];
    if (year >= 0 && year <= 9999) {
        std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                      year, month0 + 1, day, hour, min, sec, ms);
    } else if (year < 0) {
        std::snprintf(buf, sizeof(buf), "-%06d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                      -year, month0 + 1, day, hour, min, sec, ms);
    } else {
        std::snprintf(buf, sizeof(buf), "+%06d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                      year, month0 + 1, day, hour, min, sec, ms);
    }
    return std::string(buf);
}

ParsedCron parse_raw(std::string_view expression, const ParseOptions& options) {
    std::string source_owned;
    std::string_view source = expression;
    auto tokens = scan_tokens(source);

    if (tokens.empty()) {
        throw CronError("EMPTY_EXPRESSION",
                        "Invalid cron expression: \"" + std::string(expression) + "\"",
                        std::string(expression));
    }

    if (options.allow_aliases && tokens.size() == 1 && tokens[0].front() == '@') {
        const auto alias = lookup_alias(tokens[0]);
        if (!alias.has_value() || (alias->requires_seconds && !options.allow_seconds)) {
            throw CronError("INVALID_ALIAS",
                            "Invalid cron expression: \"" + std::string(expression) + "\" - unknown alias",
                            std::string(expression));
        }
        source_owned = std::string(alias->expr);
        source = source_owned;
        tokens = scan_tokens(source);
    }

    const std::size_t count = tokens.size();
    const bool has_seconds = options.allow_seconds && count == 6;
    if (count != 5 && !has_seconds) {
        throw CronError("INVALID_FIELD_COUNT",
                        "Invalid cron expression: \"" + std::string(expression) + "\" - field count",
                        std::string(expression));
    }

    ParsedCron p;
    p.has_seconds = has_seconds;
    std::size_t offset = 0;

    if (has_seconds) {
        const auto tok = tokens[0];
        p.second_is_wildcard = (tok == "*");
        if (p.second_is_wildcard) {
            p.second = range_vec(0, 59);
        } else {
            auto f = parse_field_token(tok, 0, 59, nullptr);
            if (!f.has_value()) {
                throw CronError("INVALID_SECOND",
                                "Invalid cron expression: \"" + std::string(expression) + "\" - second",
                                std::string(expression));
            }
            p.second = std::move(*f);
        }
        offset = 1;
    } else {
        p.second = {0};
        p.second_is_wildcard = false;
    }

    struct Def {
        const char* code;
        const char* label;
        int min_v;
        int max_v;
        int (*name_fn)(std::string_view);
    };
    const std::array<Def, 5> defs = {{
        {"INVALID_MINUTE", "minute", 0, 59, nullptr},
        {"INVALID_HOUR", "hour", 0, 23, nullptr},
        {"INVALID_DAY", "day", 1, 31, nullptr},
        {"INVALID_MONTH", "month", 1, 12, lookup_month_name},
        {"INVALID_WEEKDAY", "weekday", 0, 7, lookup_weekday_name},
    }};

    std::array<std::vector<int>, 5> fields;
    std::array<bool, 5> wildcards = {false, false, false, false, false};

    for (std::size_t idx = 0; idx < 5; ++idx) {
        const auto tok = tokens[offset + idx];
        const auto& def = defs[idx];
        wildcards[idx] = (tok == "*");
        if (wildcards[idx]) {
            if (idx == 3) fields[idx] = range_vec(0, 11);
            else if (idx == 4) fields[idx] = range_vec(0, 6);
            else fields[idx] = range_vec(def.min_v, def.max_v);
            continue;
        }

        // Fast pure-digit path
        bool pure = !tok.empty();
        for (char c : tok) if (!is_ascii_digit(c)) { pure = false; break; }
        if (pure) {
            std::size_t pos = 0;
            std::int64_t val = 0;
            parse_safe_uint(tok, pos, val);
            if (val < def.min_v || val > def.max_v) {
                throw CronError(def.code,
                                "Invalid cron expression: \"" + std::string(expression) + "\" - " + def.label,
                                std::string(expression));
            }
            if (idx == 3) fields[idx] = {static_cast<int>(val - 1)};
            else if (idx == 4 && val == 7) fields[idx] = {0};
            else fields[idx] = {static_cast<int>(val)};
            continue;
        }

        auto parsed_field = parse_field_token(tok, def.min_v, def.max_v, def.name_fn);
        if (!parsed_field.has_value()) {
            throw CronError(def.code,
                            "Invalid cron expression: \"" + std::string(expression) + "\" - " + def.label,
                            std::string(expression));
        }
        if (idx == 3) {
            for (int& v : *parsed_field) --v;
            fields[idx] = std::move(*parsed_field);
        } else if (idx == 4) {
            fields[idx] = normalize_weekday(std::move(*parsed_field));
        } else {
            fields[idx] = std::move(*parsed_field);
        }
    }

    p.minute = std::move(fields[0]);
    p.hour = std::move(fields[1]);
    p.day = std::move(fields[2]);
    p.month = std::move(fields[3]);
    p.weekday = std::move(fields[4]);
    p.minute_is_wildcard = wildcards[0];
    p.hour_is_wildcard = wildcards[1];
    p.day_is_wildcard = wildcards[2];
    p.month_is_wildcard = wildcards[3];
    p.weekday_is_wildcard = wildcards[4];

    if (!has_valid_day_month(p)) {
        throw CronError("IMPOSSIBLE_DATE",
                        "Invalid cron expression: \"" + std::string(expression) + "\" - impossible day/month",
                        std::string(expression));
    }
    return p;
}

std::string describe_parsed(const ParsedCron& p) {
    std::vector<std::string> parts;

    if (p.has_seconds) {
        if (p.second.size() == 60) {
            parts.push_back("Every second");
        } else if (auto step = detect_step(p.second, 0, 59); step && p.second[0] == 0 && *step > 1) {
            parts.push_back("Every " + std::to_string(*step) + " seconds");
        } else if (p.second.size() == 1) {
            if (p.second[0] != 0) parts.push_back("At second " + std::to_string(p.second[0]));
        } else {
            std::vector<std::string> ss;
            for (int s : p.second) ss.push_back(std::to_string(s));
            parts.push_back("At seconds " + format_string_list(ss));
        }
    }

    const bool has_specific = (p.minute.size() == 1 && p.hour.size() == 1);
    const auto hour_step = (p.hour.size() >= 2) ? detect_step(p.hour, 0, 23) : std::nullopt;
    const bool has_multi_specific = (p.minute.size() == 1 && p.hour.size() > 1 && p.hour.size() <= 5 && !hour_step);

    if (has_specific && !hour_step) {
        parts.push_back("At " + format_time(p.hour[0], p.minute[0]));
    } else if (has_multi_specific) {
        std::vector<std::string> ts;
        for (int h : p.hour) ts.push_back(format_time(h, p.minute[0]));
        parts.push_back("At " + format_string_list(ts));
    } else if (p.minute.size() == 1 && p.minute[0] == 0 && p.hour.size() == 24) {
        parts.push_back("Every hour");
    } else {
        const bool single_min_zero = (p.minute.size() == 1 && p.minute[0] == 0);
        if (!(single_min_zero && hour_step)) {
            if (p.minute.size() == 60) parts.push_back("Every minute");
            else if (p.minute.size() == 1) parts.push_back("At minute " + std::to_string(p.minute[0]));
            else if (auto st = detect_step(p.minute, 0, 59); st && p.minute[0] == 0 && *st > 1)
                parts.push_back("Every " + std::to_string(*st) + " minutes");
            else if (is_consecutive(p.minute) && p.minute.size() > 2)
                parts.push_back("At minutes " + std::to_string(p.minute.front()) + "-" + std::to_string(p.minute.back()));
            else {
                std::vector<std::string> ms;
                for (int m : p.minute) ms.push_back(std::to_string(m));
                parts.push_back("At minutes " + format_string_list(ms));
            }
        }
        if (p.hour.size() < 24) {
            if (p.hour.size() == 1) parts.push_back("at " + format_hour(p.hour[0]));
            else if (hour_step && p.hour[0] == 0 && p.hour.size() >= 4)
                parts.push_back("every " + std::to_string(*hour_step) + " hours");
            else if (is_consecutive(p.hour) && p.hour.size() > 2)
                parts.push_back("between " + format_hour(p.hour.front()) + " and " + format_hour(p.hour.back()));
            else {
                std::vector<std::string> hs;
                for (int h : p.hour) hs.push_back(format_hour(h));
                parts.push_back("at " + format_string_list(hs));
            }
        }
    }

    const bool or_mode = !p.day_is_wildcard && !p.weekday_is_wildcard;
    const bool day_full = p.day.size() == 31;
    const bool wd_full = p.weekday.size() == 7;
    const bool every_day = or_mode && (day_full || wd_full) && !(day_full && wd_full);

    std::string day_part;
    if (every_day) {
        day_part = "every day";
    } else if (!p.day_is_wildcard && p.day.size() < 31) {
        if (p.day.size() == 1) day_part = "on the " + format_ordinal(p.day[0]);
        else if (auto st = detect_step(p.day, 1, 31); st && p.day[0] == 1 && p.day.size() >= 4)
            day_part = "every " + std::to_string(*st) + " days";
        else if (is_consecutive(p.day) && p.day.size() > 1)
            day_part = "on the " + format_ordinal(p.day.front()) + " through " + format_ordinal(p.day.back());
        else {
            std::vector<std::string> ds;
            for (int d : p.day) ds.push_back(format_ordinal(d));
            day_part = "on the " + format_string_list(ds);
        }
    }

    std::string wd_part;
    if (!every_day && !p.weekday_is_wildcard && p.weekday.size() < 7) {
        if (p.weekday.size() == 1) wd_part = "on " + std::string(kWeekdayNamesLong[static_cast<std::size_t>(p.weekday[0])]) + "s";
        else if (p.weekday == std::vector<int>{1, 2, 3, 4, 5}) wd_part = "on weekdays";
        else if (p.weekday == std::vector<int>{0, 6}) wd_part = "on weekends";
        else if (auto wrap = detect_weekday_wrap(p.weekday))
            wd_part = "on " + std::string(kWeekdayNamesLong[static_cast<std::size_t>(*wrap)]) + " through Sunday";
        else if (is_consecutive(p.weekday))
            wd_part = "on " + std::string(kWeekdayNamesLong[static_cast<std::size_t>(p.weekday.front())]) +
                      " through " + std::string(kWeekdayNamesLong[static_cast<std::size_t>(p.weekday.back())]);
        else {
            std::vector<std::string> ws;
            for (int d : p.weekday) ws.push_back(std::string(kWeekdayNamesLong[static_cast<std::size_t>(d)]) + "s");
            wd_part = "on " + format_string_list(ws);
        }
    }

    std::string month_part;
    if (p.month.size() < 12) {
        if (p.month.size() == 1) month_part = "in " + std::string(kMonthNamesLong[static_cast<std::size_t>(p.month[0])]);
        else if (auto st = detect_step(p.month, 0, 11); st && p.month[0] == 0 && p.month.size() >= 3)
            month_part = "every " + std::to_string(*st) + " months";
        else if (is_consecutive(p.month) && p.month.size() > 1)
            month_part = "in " + std::string(kMonthNamesLong[static_cast<std::size_t>(p.month.front())]) +
                         "-" + std::string(kMonthNamesLong[static_cast<std::size_t>(p.month.back())]);
        else {
            std::vector<std::string> ms;
            for (int m : p.month) ms.push_back(std::string(kMonthNamesLong[static_cast<std::size_t>(m)]));
            month_part = "in " + format_string_list(ms);
        }
    }

    if (!day_part.empty() && !wd_part.empty()) {
        std::string combined = day_part + " or " + wd_part;
        parts.push_back(!month_part.empty() ? combined + " " + month_part : combined);
    } else if (!day_part.empty()) {
        parts.push_back(!month_part.empty() ? day_part + " " + month_part : day_part);
    } else if (!wd_part.empty()) {
        parts.push_back(!month_part.empty() ? wd_part + " " + month_part : wd_part);
    } else if (!month_part.empty()) {
        parts.push_back(month_part);
    }

    std::string out;
    for (std::size_t i = 0; i < parts.size(); ++i) {
        if (i > 0) out += ", ";
        out += parts[i];
    }
    return out;
}

std::string describe(std::string_view expression, const ParseOptions& options) {
    try {
        return describe_parsed(parse_raw(expression, options));
    } catch (...) {
        return "Invalid cron expression";
    }
}

// CompiledCron
CompiledCron::CompiledCron(std::string expression, ParsedCron parsed)
    : expression_(std::move(expression)),
      parsed_(std::move(parsed)),
      has_seconds_(parsed_.has_seconds),
      second_mask_(build_mask64(parsed_.second)),
      minute_mask_(build_mask64(parsed_.minute)),
      hour_mask_(build_mask32(parsed_.hour)),
      day_mask_(build_mask32(parsed_.day)),
      month_mask_(build_mask32(parsed_.month)),
      weekday_mask_(build_mask32(parsed_.weekday)),
      first_second_(std::countr_zero(second_mask_)),
      last_second_(63 - std::countl_zero(second_mask_)),
      first_minute_(std::countr_zero(minute_mask_)),
      last_minute_(63 - std::countl_zero(minute_mask_)),
      first_hour_(std::countr_zero(hour_mask_)),
      last_hour_(31 - std::countl_zero(hour_mask_)),
      all_days_(parsed_.day_is_wildcard && parsed_.month_is_wildcard && parsed_.weekday_is_wildcard),
      second_is_wildcard_(parsed_.second_is_wildcard),
      minute_is_wildcard_(parsed_.minute_is_wildcard),
      hour_is_wildcard_(parsed_.hour_is_wildcard),
      day_is_wildcard_(parsed_.day_is_wildcard),
      month_is_wildcard_(parsed_.month_is_wildcard),
      weekday_is_wildcard_(parsed_.weekday_is_wildcard) {}

bool CompiledCron::matches_wall_ms(std::int64_t wall_ms) const noexcept {
    const std::int64_t days = floor_div(wall_ms, kDayMs);
    const std::int64_t tod_s = (wall_ms - days * kDayMs) / 1000;
    const int s = static_cast<int>(tod_s % 60);
    const int m = static_cast<int>((tod_s / 60) % 60);
    const int h = static_cast<int>(tod_s / 3600);

    if (has_seconds_ && !second_is_wildcard_ && !((second_mask_ >> s) & 1ULL)) return false;
    if (!minute_is_wildcard_ && !((minute_mask_ >> m) & 1ULL)) return false;
    if (!hour_is_wildcard_ && !((hour_mask_ >> h) & 1U)) return false;
    if (all_days_) return true;

    const auto [year, month0, day] = civil_from_days(days);
    (void)year;
    if (!month_is_wildcard_ && !((month_mask_ >> month0) & 1U)) return false;
    if (day_is_wildcard_ && weekday_is_wildcard_) return true;
    const int wd = weekday_from_days(days);
    if (day_is_wildcard_) return ((weekday_mask_ >> wd) & 1U) != 0;
    if (weekday_is_wildcard_) return ((day_mask_ >> day) & 1U) != 0;
    return (((day_mask_ >> day) & 1U) != 0) || (((weekday_mask_ >> wd) & 1U) != 0);
}

bool CompiledCron::is_match_ms(std::int64_t utc_ms, const std::optional<std::string>& tz) const {
    if (tz.has_value()) {
        validate_timezone(*tz);
        const auto wall = is_zero_offset_timezone(*tz) ? utc_ms : wall_clock_ms_cached(utc_ms, *tz);
        return matches_wall_ms(wall);
    }
    return matches_wall_ms(utc_ms);
}

std::int64_t CompiledCron::find_day(std::int64_t start_days, bool forward, int max_iterations) const {
    std::int64_t days = start_days;
    auto [year, month0, day] = civil_from_days(days);
    const std::uint32_t dmask = day_is_wildcard_ ? 0U : day_mask_;
    const std::uint32_t wmask = weekday_is_wildcard_ ? 0U : weekday_mask_;
    const std::uint32_t any_day = (dmask == 0U && wmask == 0U) ? ~std::uint32_t{0} : 0U;

    for (int i = 0; i < max_iterations; ++i) {
        const int dim = get_days_in_month(year, month0);
        if (day == 0) day = dim;
        if ((month_mask_ >> month0) & 1U) {
            std::uint32_t bits = dmask | any_day;
            if (wmask != 0U) {
                const int w1 = static_cast<int>(floor_mod(days - day + 5, 7));
                std::uint32_t p = (((wmask | (wmask << 7)) >> w1) & 127U) << 1;
                p |= p << 7;
                bits |= p | (p << 14) | (p << 28);
            }
            bits = forward ? (bits & (~std::uint32_t{0} << day))
                           : (bits & (~std::uint32_t{0} >> (31 - day)) & ~std::uint32_t{1});
            if (bits != 0U) {
                const int d = forward ? std::countr_zero(bits) : (31 - std::countl_zero(bits));
                if (d <= dim) return days + d - day;
            }
        }
        if (forward) {
            days += dim - day + 1;
            day = 1;
            if (++month0 > 11) {
                month0 = 0;
                ++year;
            }
        } else {
            days -= day;
            day = 0;
            if (--month0 < 0) {
                month0 = 11;
                --year;
            }
        }
    }
    throw CronError("SEARCH_EXHAUSTED",
                    "No match found for \"" + expression_ + "\" within iteration limit",
                    expression_);
}

std::int64_t CompiledCron::find_wall_ms(std::int64_t start_wall_ms, bool forward, int max_iterations) const {
    const int fh = forward ? first_hour_ : last_hour_;
    const int fm = forward ? first_minute_ : last_minute_;
    const int fs = forward ? first_second_ : last_second_;

    std::int64_t days = floor_div(start_wall_ms, kDayMs);
    const std::int64_t tod_s = (start_wall_ms - days * kDayMs) / 1000;
    const int s0 = static_cast<int>(tod_s % 60);
    const int m0 = static_cast<int>((tod_s / 60) % 60);
    const int h0 = static_cast<int>(tod_s / 3600);

    int h = hour_is_wildcard_ ? h0 : (forward ? next_bit32(hour_mask_, h0, 23) : prev_bit32(hour_mask_, h0));
    int m = fm;
    int s = has_seconds_ ? fs : 0;

    if (h == h0) {
        m = minute_is_wildcard_ ? m0 : (forward ? next_bit64(minute_mask_, m0, 59) : prev_bit64(minute_mask_, m0));
        if (m == m0 && has_seconds_) {
            s = second_is_wildcard_ ? s0 : (forward ? next_bit64(second_mask_, s0, 59) : prev_bit64(second_mask_, s0));
            if (s < 0) {
                s = fs;
                m = forward ? next_bit64(minute_mask_, m0 + 1, 59) : prev_bit64(minute_mask_, m0 - 1);
            }
        } else if (m != m0 && has_seconds_) {
            s = fs;
        }
        if (m < 0) {
            m = fm;
            s = has_seconds_ ? fs : 0;
            h = forward ? next_bit32(hour_mask_, h0 + 1, 23) : prev_bit32(hour_mask_, h0 - 1);
        }
    }

    if (h < 0) {
        h = fh;
        m = fm;
        s = has_seconds_ ? fs : 0;
        days += forward ? 1 : -1;
    }

    if (!all_days_) {
        const std::int64_t found_days = find_day(days, forward, max_iterations);
        if (found_days != days) {
            days = found_days;
            h = fh;
            m = fm;
            s = has_seconds_ ? fs : 0;
        }
    }

    return days * kDayMs + h * 3'600'000LL + m * 60'000LL + (has_seconds_ ? s * 1000LL : 0LL);
}

std::int64_t CompiledCron::next_from_ms(
    std::int64_t from_ms,
    const std::optional<std::string>& tz,
    int max_iterations) const {
    const bool use_tz = tz.has_value() && !is_zero_offset_timezone(*tz);
    const std::chrono::time_zone* zone = use_tz ? get_zone_cached(*tz) : nullptr;
    const std::int64_t step_ms = has_seconds_ ? 1000LL : 60'000LL;
    const std::int64_t base_ms = use_tz ? wall_ms_with_zone(from_ms, zone) : from_ms;
    const std::int64_t start_wall = floor_div(base_ms, step_ms) * step_ms + step_ms;

    const std::int64_t match_wall = find_wall_ms(start_wall, true, max_iterations);
    if (!use_tz) return match_wall;

    const std::int64_t res_utc = local_to_utc_with_zone(match_wall, zone);
    if (res_utc <= from_ms) {
        const std::int64_t shift_min = tz_offset_minutes_zone(res_utc, zone) - tz_offset_minutes_zone(res_utc + kDayMs, zone);
        if (shift_min > 0) {
            const std::int64_t second_pass = res_utc + shift_min * 60'000LL;
            if (second_pass > from_ms && matches_wall_ms(wall_ms_with_zone(second_pass, zone))) {
                return second_pass;
            }
        }
        return next_from_ms(from_ms + step_ms, tz, max_iterations);
    }
    return res_utc;
}

std::int64_t CompiledCron::prev_from_ms(
    std::int64_t from_ms,
    const std::optional<std::string>& tz,
    int max_iterations) const {
    const bool use_tz = tz.has_value() && !is_zero_offset_timezone(*tz);
    const std::chrono::time_zone* zone = use_tz ? get_zone_cached(*tz) : nullptr;
    const std::int64_t step_ms = has_seconds_ ? 1000LL : 60'000LL;
    const std::int64_t base_ms = use_tz ? wall_ms_with_zone(from_ms, zone) : from_ms;
    const std::int64_t start_wall = (floor_mod(from_ms, step_ms) == 0)
                                        ? (base_ms - step_ms)
                                        : (floor_div(base_ms, step_ms) * step_ms);

    const std::int64_t match_wall = find_wall_ms(start_wall, false, max_iterations);
    if (!use_tz) return match_wall;

    const std::int64_t res_utc = local_to_utc_with_zone(match_wall, zone);
    if (res_utc >= from_ms) {
        const std::int64_t earlier = find_wall_ms(match_wall - step_ms, false, max_iterations);
        return local_to_utc_with_zone(earlier, zone);
    }
    return res_utc;
}

std::vector<std::int64_t> CompiledCron::next_runs_ms(
    int count,
    std::int64_t from_ms,
    const std::optional<std::string>& tz,
    int max_iterations) const {
    std::vector<std::int64_t> out;
    if (count <= 0) return out;
    out.reserve(static_cast<std::size_t>(count));
    const bool use_tz = tz.has_value() && !is_zero_offset_timezone(*tz);
    const std::int64_t step_ms = has_seconds_ ? 1000LL : 60'000LL;
    if (!use_tz) {
        std::int64_t cursor = floor_div(from_ms, step_ms) * step_ms + step_ms;
        for (int i = 0; i < count; ++i) {
            const std::int64_t match = find_wall_ms(cursor, true, max_iterations);
            out.push_back(match);
            cursor = match + step_ms;
        }
        return out;
    }
    std::int64_t cur = from_ms;
    for (int i = 0; i < count; ++i) {
        const std::int64_t nxt = next_from_ms(cur, tz, max_iterations);
        out.push_back(nxt);
        cur = nxt;
    }
    return out;
}

std::vector<std::int64_t> CompiledCron::prev_runs_ms(
    int count,
    std::int64_t from_ms,
    const std::optional<std::string>& tz,
    int max_iterations) const {
    std::vector<std::int64_t> out;
    if (count <= 0) return out;
    out.reserve(static_cast<std::size_t>(count));
    const bool use_tz = tz.has_value() && !is_zero_offset_timezone(*tz);
    const std::int64_t step_ms = has_seconds_ ? 1000LL : 60'000LL;
    if (!use_tz) {
        std::int64_t cursor = (floor_mod(from_ms, step_ms) == 0)
                                  ? (from_ms - step_ms)
                                  : (floor_div(from_ms, step_ms) * step_ms);
        for (int i = 0; i < count; ++i) {
            const std::int64_t match = find_wall_ms(cursor, false, max_iterations);
            out.push_back(match);
            cursor = match - step_ms;
        }
        return out;
    }
    std::int64_t cur = from_ms;
    for (int i = 0; i < count; ++i) {
        const std::int64_t prv = prev_from_ms(cur, tz, max_iterations);
        out.push_back(prv);
        cur = prv;
    }
    return out;
}

std::string CompiledCron::describe() const {
    return describe_parsed(parsed_);
}

// LRU Cache
std::string CronLRUCache::make_key(std::string_view expression, const ParseOptions& options) {
    std::string key;
    key.reserve(expression.size() + 3);
    key.push_back(options.allow_seconds ? '1' : '0');
    key.push_back(options.allow_aliases ? '1' : '0');
    key.push_back('\0');
    key.append(expression);
    return key;
}

std::shared_ptr<const CompiledCron> CronLRUCache::get(const std::string& key) {
    std::lock_guard lock(mutex_);
    if (max_size_ == 0) {
        ++misses_;
        return nullptr;
    }
    auto it = map_.find(key);
    if (it == map_.end()) {
        ++misses_;
        return nullptr;
    }
    ++hits_;
    list_.splice(list_.begin(), list_, it->second);
    return it->second->second;
}

void CronLRUCache::put(const std::string& key, std::shared_ptr<const CompiledCron> value) {
    std::lock_guard lock(mutex_);
    if (max_size_ == 0) return;
    if (auto it = map_.find(key); it != map_.end()) {
        it->second->second = std::move(value);
        list_.splice(list_.begin(), list_, it->second);
        return;
    }
    if (list_.size() >= max_size_) {
        const auto& last = list_.back();
        map_.erase(last.first);
        list_.pop_back();
        ++evictions_;
    }
    list_.emplace_front(key, std::move(value));
    map_.emplace(key, list_.begin());
}

void CronLRUCache::set_max_size(std::size_t max_size) {
    std::lock_guard lock(mutex_);
    max_size_ = max_size;
    while (list_.size() > max_size_) {
        map_.erase(list_.back().first);
        list_.pop_back();
        ++evictions_;
    }
}

void CronLRUCache::clear() {
    std::lock_guard lock(mutex_);
    list_.clear();
    map_.clear();
    hits_ = 0;
    misses_ = 0;
    evictions_ = 0;
}

CacheStats CronLRUCache::stats() const {
    std::lock_guard lock(mutex_);
    const std::uint64_t total = hits_ + misses_;
    return CacheStats{
        .size = list_.size(),
        .max_size = max_size_,
        .hits = hits_,
        .misses = misses_,
        .evictions = evictions_,
        .hit_rate = total == 0 ? 0.0 : static_cast<double>(hits_) / static_cast<double>(total),
    };
}

// Public API
void configure_cache(std::size_t max_size) { default_cache().set_max_size(max_size); }
void clear_cache() { default_cache().clear(); }
CacheStats get_cache_stats() { return default_cache().stats(); }

std::shared_ptr<const CompiledCron> compile(
    std::string_view expression,
    const ParseOptions& options,
    bool use_cache) {
    if (use_cache) {
        const std::string key = CronLRUCache::make_key(expression, options);
        if (auto hit = default_cache().get(key)) return hit;
        auto compiled = std::make_shared<CompiledCron>(std::string(expression), parse_raw(expression, options));
        default_cache().put(key, compiled);
        return compiled;
    }
    return std::make_shared<CompiledCron>(std::string(expression), parse_raw(expression, options));
}

ParsedCron parse(std::string_view expression, const ParseOptions& options, bool use_cache) {
    return compile(expression, options, use_cache)->parsed();
}

bool is_valid(std::string_view expression, const ParseOptions& options, bool use_cache) {
    try {
        (void)compile(expression, options, use_cache);
        return true;
    } catch (...) {
        return false;
    }
}

bool is_match(std::string_view expression, std::int64_t utc_ms, const CronOptions& options) {
    return compile(expression, {options.allow_seconds, options.allow_aliases}, options.use_cache)
        ->is_match_ms(utc_ms, options.timezone);
}

std::int64_t next_run_ms(std::string_view expression, const CronOptions& options) {
    const std::int64_t from = options.from_ms.value_or(now_utc_ms());
    return compile(expression, {options.allow_seconds, options.allow_aliases}, options.use_cache)
        ->next_from_ms(from, options.timezone, options.max_iterations);
}

std::int64_t previous_run_ms(std::string_view expression, const CronOptions& options) {
    const std::int64_t from = options.from_ms.value_or(now_utc_ms());
    return compile(expression, {options.allow_seconds, options.allow_aliases}, options.use_cache)
        ->prev_from_ms(from, options.timezone, options.max_iterations);
}

std::vector<std::int64_t> next_runs_ms(std::string_view expression, int count, const CronOptions& options) {
    const std::int64_t from = options.from_ms.value_or(now_utc_ms());
    return compile(expression, {options.allow_seconds, options.allow_aliases}, options.use_cache)
        ->next_runs_ms(count, from, options.timezone, options.max_iterations);
}

std::vector<std::int64_t> previous_runs_ms(std::string_view expression, int count, const CronOptions& options) {
    const std::int64_t from = options.from_ms.value_or(now_utc_ms());
    return compile(expression, {options.allow_seconds, options.allow_aliases}, options.use_cache)
        ->prev_runs_ms(count, from, options.timezone, options.max_iterations);
}

// Batch
BatchResult execute_batch_task(const BatchTask& task, std::size_t index) {
    BatchResult res;
    res.index = index;
    try {
        ParseOptions po{task.allow_seconds, task.allow_aliases};
        if (task.operation == "validate") {
            res.ok = true;
            res.has_valid = true;
            res.valid = is_valid(task.expression, po);
            return res;
        }
        auto compiled = compile(task.expression, po);
        if (task.operation == "parse") {
            res.ok = true;
            return res;
        }
        if (task.operation == "describe") {
            res.ok = true;
            res.description = compiled->describe();
            return res;
        }
        if (!task.timestamp.has_value()) {
            throw CronError("INVALID_TIMESTAMP", task.operation + " requires timestamp", task.expression);
        }
        const std::int64_t ms = parse_iso_timestamp_ms(*task.timestamp);
        if (task.operation == "match") {
            res.ok = true;
            res.has_matched = true;
            res.matched = compiled->is_match_ms(ms, task.timezone);
        } else if (task.operation == "next") {
            res.ok = true;
            res.timestamps.push_back(format_utc_iso_ms(compiled->next_from_ms(ms, task.timezone, task.max_iterations)));
        } else if (task.operation == "prev") {
            res.ok = true;
            res.timestamps.push_back(format_utc_iso_ms(compiled->prev_from_ms(ms, task.timezone, task.max_iterations)));
        } else if (task.operation == "next_n") {
            res.ok = true;
            for (auto v : compiled->next_runs_ms(task.count, ms, task.timezone, task.max_iterations)) {
                res.timestamps.push_back(format_utc_iso_ms(v));
            }
        } else if (task.operation == "prev_n") {
            res.ok = true;
            for (auto v : compiled->prev_runs_ms(task.count, ms, task.timezone, task.max_iterations)) {
                res.timestamps.push_back(format_utc_iso_ms(v));
            }
        } else {
            throw CronError("INVALID_OPERATION", "Unknown operation: " + task.operation, task.expression);
        }
    } catch (const CronError& e) {
        res.ok = false;
        res.error_code = e.code();
        res.error_message = e.what();
    } catch (const std::exception& e) {
        res.ok = false;
        res.error_code = "INTERNAL_ERROR";
        res.error_message = e.what();
    }
    return res;
}

std::vector<BatchResult> batch_evaluate_sequential(const std::vector<BatchTask>& tasks) {
    std::vector<BatchResult> out(tasks.size());
    for (std::size_t i = 0; i < tasks.size(); ++i) {
        out[i] = execute_batch_task(tasks[i], i);
    }
    return out;
}

std::vector<BatchResult> batch_evaluate_parallel(const std::vector<BatchTask>& tasks, std::size_t num_threads) {
    if (tasks.size() < 256) return batch_evaluate_sequential(tasks);
    if (num_threads == 0) {
        const unsigned hw = std::thread::hardware_concurrency();
        num_threads = hw > 0 ? std::min<std::size_t>(hw, 8) : 4;
    }
    num_threads = std::min(num_threads, tasks.size());
    std::vector<BatchResult> out(tasks.size());
    const std::size_t chunk = (tasks.size() + num_threads - 1) / num_threads;
    {
        std::vector<std::jthread> threads;
        threads.reserve(num_threads);
        for (std::size_t t = 0; t < num_threads; ++t) {
            const std::size_t begin = t * chunk;
            if (begin >= tasks.size()) break;
            const std::size_t end = std::min(begin + chunk, tasks.size());
            threads.emplace_back([&, begin, end]() {
                for (std::size_t i = begin; i < end; ++i) {
                    out[i] = execute_batch_task(tasks[i], i);
                }
            });
        }
    } // jthread destructors join all workers deterministically
    return out;
}

// Baseline namespace (linear scans, uncached zone lookup, day-by-day walk)
namespace baseline {
namespace {

bool linear_in(const std::vector<int>& v, int val) noexcept {
    for (int x : v) if (x == val) return true;
    return false;
}

int linear_seek(const std::vector<int>& v, int target, bool forward) noexcept {
    if (forward) {
        for (int x : v) if (x >= target) return x;
    } else {
        for (auto it = v.rbegin(); it != v.rend(); ++it) {
            if (*it <= target) return *it;
        }
    }
    return -1;
}

bool matches_day_bl(const ParsedCron& p, int day, int wd) noexcept {
    if (p.day_is_wildcard && p.weekday_is_wildcard) return true;
    if (p.day_is_wildcard) return linear_in(p.weekday, wd);
    if (p.weekday_is_wildcard) return linear_in(p.day, day);
    return linear_in(p.day, day) || linear_in(p.weekday, wd);
}

bool matches_wall_bl(const ParsedCron& p, std::int64_t wall_ms) noexcept {
    const std::int64_t days = floor_div(wall_ms, kDayMs);
    const std::int64_t tod_s = (wall_ms - days * kDayMs) / 1000;
    const int s = static_cast<int>(tod_s % 60);
    const int m = static_cast<int>((tod_s / 60) % 60);
    const int h = static_cast<int>(tod_s / 3600);
    if (p.has_seconds && !p.second_is_wildcard && !linear_in(p.second, s)) return false;
    if (!p.minute_is_wildcard && !linear_in(p.minute, m)) return false;
    if (!p.hour_is_wildcard && !linear_in(p.hour, h)) return false;
    const auto [year, month0, day] = civil_from_days(days);
    (void)year;
    if (!p.month_is_wildcard && !linear_in(p.month, month0)) return false;
    return matches_day_bl(p, day, weekday_from_days(days));
}

std::int64_t find_wall_bl(const ParsedCron& p, std::string_view expr, std::int64_t start_wall_ms, bool forward, int max_iter) {
    const std::int64_t start_days = floor_div(start_wall_ms, kDayMs);
    const std::int64_t tod_s = (start_wall_ms - start_days * kDayMs) / 1000;
    int s = static_cast<int>(tod_s % 60);
    int m = static_cast<int>((tod_s / 60) % 60);
    int h = static_cast<int>(tod_s / 3600);
    auto [year, month0, day] = civil_from_days(start_days);

    const int fh = forward ? p.hour.front() : p.hour.back();
    const int fm = forward ? p.minute.front() : p.minute.back();
    const int fs = forward ? p.second.front() : p.second.back();

    auto step_month = [&](int& month_steps) {
        if (forward) {
            if (++month0 > 11) { month0 = 0; ++year; }
            day = 1;
        } else {
            if (--month0 < 0) { month0 = 11; --year; }
            day = get_days_in_month(year, month0);
        }
        h = fh; m = fm; s = p.has_seconds ? fs : 0;
        ++month_steps;
    };
    auto step_day = [&](int dim, int& month_steps) {
        if (forward) {
            if (day < dim) ++day;
            else { day = 1; if (++month0 > 11) { month0 = 0; ++year; } ++month_steps; }
        } else {
            if (day > 1) --day;
            else { if (--month0 < 0) { month0 = 11; --year; } day = get_days_in_month(year, month0); ++month_steps; }
        }
        h = fh; m = fm; s = p.has_seconds ? fs : 0;
    };

    int month_steps = 0;
    while (month_steps < max_iter) {
        if (!p.month_is_wildcard && !linear_in(p.month, month0)) {
            step_month(month_steps);
            continue;
        }
        const int dim = get_days_in_month(year, month0);
        const std::int64_t cur_days = days_from_civil(year, month0, day);
        if (!matches_day_bl(p, day, weekday_from_days(cur_days))) {
            step_day(dim, month_steps);
            continue;
        }
        const int nh = linear_seek(p.hour, h, forward);
        if (nh < 0) {
            step_day(dim, month_steps);
            continue;
        }
        if (nh != h) { h = nh; m = fm; s = p.has_seconds ? fs : 0; }
        const int nm = linear_seek(p.minute, m, forward);
        if (nm < 0) {
            const int next_h = linear_seek(p.hour, forward ? h + 1 : h - 1, forward);
            if (next_h < 0) step_day(dim, month_steps);
            else { h = next_h; m = fm; s = p.has_seconds ? fs : 0; }
            continue;
        }
        if (nm != m) { m = nm; s = p.has_seconds ? fs : 0; }
        if (p.has_seconds) {
            const int ns = linear_seek(p.second, s, forward);
            if (ns < 0) {
                const int next_m = linear_seek(p.minute, forward ? m + 1 : m - 1, forward);
                if (next_m < 0) {
                    const int next_h = linear_seek(p.hour, forward ? h + 1 : h - 1, forward);
                    if (next_h < 0) step_day(dim, month_steps);
                    else { h = next_h; m = fm; s = fs; }
                } else {
                    m = next_m; s = fs;
                }
                continue;
            }
            s = ns;
        } else {
            s = 0;
        }
        return cur_days * kDayMs + h * 3'600'000LL + m * 60'000LL + s * 1000LL;
    }
    throw CronError("SEARCH_EXHAUSTED", "No match found for \"" + std::string(expr) + "\" within iteration limit", std::string(expr));
}

} // namespace

ParsedCron parse(std::string_view expression, const ParseOptions& options) {
    return parse_raw(expression, options);
}

bool is_valid(std::string_view expression, const ParseOptions& options) {
    try { (void)parse_raw(expression, options); return true; } catch (...) { return false; }
}

bool is_match_ms(std::string_view expression, std::int64_t utc_ms, const CronOptions& options) {
    const auto p = parse_raw(expression, {options.allow_seconds, options.allow_aliases});
    const auto wall = (options.timezone.has_value() && !is_zero_offset_timezone(*options.timezone))
                          ? wall_clock_ms_baseline(utc_ms, *options.timezone)
                          : utc_ms;
    return matches_wall_bl(p, wall);
}

std::int64_t next_run_ms(std::string_view expression, const CronOptions& options) {
    const auto p = parse_raw(expression, {options.allow_seconds, options.allow_aliases});
    const std::int64_t from_ms = options.from_ms.value_or(now_utc_ms());
    const bool use_tz = options.timezone.has_value() && !is_zero_offset_timezone(*options.timezone);
    const std::int64_t step_ms = p.has_seconds ? 1000LL : 60'000LL;
    const std::int64_t base_ms = use_tz ? wall_clock_ms_baseline(from_ms, *options.timezone) : from_ms;
    const std::int64_t start_wall = floor_div(base_ms, step_ms) * step_ms + step_ms;
    const std::int64_t match_wall = find_wall_bl(p, expression, start_wall, true, options.max_iterations);
    if (!use_tz) return match_wall;
    const std::int64_t res_utc = local_wall_to_utc_baseline(match_wall, *options.timezone);
    if (res_utc <= from_ms) {
        const std::int64_t shift_min = (wall_clock_ms_baseline(res_utc, *options.timezone) - res_utc) / 60'000LL -
                                       (wall_clock_ms_baseline(res_utc + kDayMs, *options.timezone) - (res_utc + kDayMs)) / 60'000LL;
        if (shift_min > 0) {
            const std::int64_t cand = res_utc + shift_min * 60'000LL;
            if (cand > from_ms && matches_wall_bl(p, wall_clock_ms_baseline(cand, *options.timezone))) return cand;
        }
        CronOptions next_opts = options;
        next_opts.from_ms = from_ms + step_ms;
        return baseline::next_run_ms(expression, next_opts);
    }
    return res_utc;
}

std::int64_t previous_run_ms(std::string_view expression, const CronOptions& options) {
    const auto p = parse_raw(expression, {options.allow_seconds, options.allow_aliases});
    const std::int64_t from_ms = options.from_ms.value_or(now_utc_ms());
    const bool use_tz = options.timezone.has_value() && !is_zero_offset_timezone(*options.timezone);
    const std::int64_t step_ms = p.has_seconds ? 1000LL : 60'000LL;
    const std::int64_t base_ms = use_tz ? wall_clock_ms_baseline(from_ms, *options.timezone) : from_ms;
    const std::int64_t start_wall = (floor_mod(from_ms, step_ms) == 0)
                                        ? (base_ms - step_ms)
                                        : (floor_div(base_ms, step_ms) * step_ms);
    const std::int64_t match_wall = find_wall_bl(p, expression, start_wall, false, options.max_iterations);
    if (!use_tz) return match_wall;
    const std::int64_t res_utc = local_wall_to_utc_baseline(match_wall, *options.timezone);
    if (res_utc >= from_ms) {
        const std::int64_t earlier = find_wall_bl(p, expression, match_wall - step_ms, false, options.max_iterations);
        return local_wall_to_utc_baseline(earlier, *options.timezone);
    }
    return res_utc;
}

std::vector<std::int64_t> next_runs_ms(std::string_view expression, int count, const CronOptions& options) {
    std::vector<std::int64_t> out;
    if (count <= 0) return out;
    CronOptions cur = options;
    for (int i = 0; i < count; ++i) {
        const auto n = baseline::next_run_ms(expression, cur);
        out.push_back(n);
        cur.from_ms = n;
    }
    return out;
}

std::vector<std::int64_t> previous_runs_ms(std::string_view expression, int count, const CronOptions& options) {
    std::vector<std::int64_t> out;
    if (count <= 0) return out;
    CronOptions cur = options;
    for (int i = 0; i < count; ++i) {
        const auto pv = baseline::previous_run_ms(expression, cur);
        out.push_back(pv);
        cur.from_ms = pv;
    }
    return out;
}

} // namespace baseline
} // namespace chronobench
