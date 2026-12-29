#include <iostream>
#include <sstream>
#include <string>
#include "chronobench/cron.hpp"

static std::string arr_json(const std::vector<int>& v) {
    std::string s = "[";
    for (std::size_t i = 0; i < v.size(); ++i) {
        if (i) s += ",";
        s += std::to_string(v[i]);
    }
    return s + "]";
}

static std::string extract_expr(const std::string& line) {
    auto pos = line.find("\"expression\"");
    if (pos == std::string::npos) return "";
    pos = line.find(':', pos);
    pos = line.find('"', pos);
    if (pos == std::string::npos) return "";
    std::string out;
    for (std::size_t i = pos + 1; i < line.size(); ++i) {
        char c = line[i];
        if (c == '\\' && i + 1 < line.size()) {
            char n = line[++i];
            if (n == 't') out.push_back('\t');
            else if (n == 'n') out.push_back('\n');
            else out.push_back(n);
        } else if (c == '"') {
            break;
        } else {
            out.push_back(c);
        }
    }
    return out;
}

int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty()) continue;
        std::string expr = extract_expr(line);
        try {
            auto p = chronobench::parse_raw(expr);
            std::cout << "{\"ok\":true"
                      << ",\"minute\":" << arr_json(p.minute)
                      << ",\"hour\":" << arr_json(p.hour)
                      << ",\"day\":" << arr_json(p.day)
                      << ",\"month\":" << arr_json(p.month)
                      << ",\"weekday\":" << arr_json(p.weekday)
                      << "}\n";
        } catch (const chronobench::CronError& e) {
            std::cout << "{\"ok\":false,\"error_code\":\"" << e.code() << "\"}\n";
        }
    }
    return 0;
}
