#include "chronobench/cron.hpp"

#include <chrono>
#include <cctype>
#include <iostream>
#include <map>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace {

// Minimal RFC-8259 JSON parser/serializer (zero external dependencies)
struct JsonValue {
    enum class Type { Null, Bool, Number, String, Object };
    Type type = Type::Null;
    bool bool_val = false;
    double num_val = 0.0;
    std::string str_val;
    std::map<std::string, JsonValue> obj_val;
};

class JsonParser {
public:
    explicit JsonParser(std::string_view input) : s_(input) {}

    JsonValue parse() {
        skip_ws();
        JsonValue v = parse_value();
        skip_ws();
        if (i_ != s_.size()) throw std::runtime_error("Trailing characters in JSON");
        return v;
    }

private:
    std::string_view s_;
    std::size_t i_ = 0;

    void skip_ws() {
        while (i_ < s_.size() && std::isspace(static_cast<unsigned char>(s_[i_]))) ++i_;
    }

    char peek() const { return i_ < s_.size() ? s_[i_] : '\0'; }

    JsonValue parse_value() {
        skip_ws();
        const char c = peek();
        if (c == '{') return parse_object();
        if (c == '"') { JsonValue v; v.type = JsonValue::Type::String; v.str_val = parse_string(); return v; }
        if (c == 't' && s_.substr(i_, 4) == "true") { i_ += 4; JsonValue v; v.type = JsonValue::Type::Bool; v.bool_val = true; return v; }
        if (c == 'f' && s_.substr(i_, 5) == "false") { i_ += 5; JsonValue v; v.type = JsonValue::Type::Bool; v.bool_val = false; return v; }
        if (c == 'n' && s_.substr(i_, 4) == "null") { i_ += 4; return JsonValue{}; }
        if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) return parse_number();
        throw std::runtime_error("Unsupported JSON token");
    }

    std::string parse_string() {
        if (peek() != '"') throw std::runtime_error("Expected '\"'");
        ++i_;
        std::string out;
        while (i_ < s_.size()) {
            const char c = s_[i_++];
            if (c == '"') return out;
            if (c == '\\') {
                if (i_ >= s_.size()) throw std::runtime_error("Unterminated escape");
                const char e = s_[i_++];
                switch (e) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case '/': out.push_back('/'); break;
                    case 'b': out.push_back('\b'); break;
                    case 'f': out.push_back('\f'); break;
                    case 'n': out.push_back('\n'); break;
                    case 'r': out.push_back('\r'); break;
                    case 't': out.push_back('\t'); break;
                    case 'u': {
                        if (i_ + 4 > s_.size()) throw std::runtime_error("Invalid unicode escape");
                        unsigned code = 0;
                        for (int k = 0; k < 4; ++k) {
                            char h = s_[i_++];
                            code <<= 4;
                            if (h >= '0' && h <= '9') code |= static_cast<unsigned>(h - '0');
                            else if (h >= 'a' && h <= 'f') code |= static_cast<unsigned>(h - 'a' + 10);
                            else if (h >= 'A' && h <= 'F') code |= static_cast<unsigned>(h - 'A' + 10);
                            else throw std::runtime_error("Invalid hex digit");
                        }
                        if (code < 0x80) {
                            out.push_back(static_cast<char>(code));
                        } else if (code < 0x800) {
                            out.push_back(static_cast<char>(0xC0 | (code >> 6)));
                            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
                        } else {
                            out.push_back(static_cast<char>(0xE0 | (code >> 12)));
                            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
                            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
                        }
                        break;
                    }
                    default: throw std::runtime_error("Invalid escape sequence");
                }
            } else {
                out.push_back(c);
            }
        }
        throw std::runtime_error("Unterminated string");
    }

    JsonValue parse_number() {
        const std::size_t start = i_;
        if (peek() == '-') ++i_;
        while (i_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[i_]))) ++i_;
        if (peek() == '.') {
            ++i_;
            while (i_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[i_]))) ++i_;
        }
        if (peek() == 'e' || peek() == 'E') {
            ++i_;
            if (peek() == '+' || peek() == '-') ++i_;
            while (i_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[i_]))) ++i_;
        }
        JsonValue v;
        v.type = JsonValue::Type::Number;
        v.num_val = std::stod(std::string(s_.substr(start, i_ - start)));
        return v;
    }

    JsonValue parse_object() {
        ++i_; // '{'
        JsonValue v;
        v.type = JsonValue::Type::Object;
        skip_ws();
        if (peek() == '}') { ++i_; return v; }
        while (true) {
            skip_ws();
            std::string key = parse_string();
            skip_ws();
            if (peek() != ':') throw std::runtime_error("Expected ':'");
            ++i_;
            JsonValue val = parse_value();
            v.obj_val.emplace(std::move(key), std::move(val));
            skip_ws();
            if (peek() == '}') { ++i_; break; }
            if (peek() != ',') throw std::runtime_error("Expected ',' or '}'");
            ++i_;
        }
        return v;
    }
};

std::string json_escape(std::string_view s) {
    std::string out;
    out.reserve(s.size() + 2);
    out.push_back('"');
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    out.push_back('"');
    return out;
}

std::string json_int_array(const std::vector<int>& arr) {
    std::string out = "[";
    for (std::size_t i = 0; i < arr.size(); ++i) {
        if (i > 0) out += ",";
        out += std::to_string(arr[i]);
    }
    out += "]";
    return out;
}

std::string json_str_array(const std::vector<std::string>& arr) {
    std::string out = "[";
    for (std::size_t i = 0; i < arr.size(); ++i) {
        if (i > 0) out += ",";
        out += json_escape(arr[i]);
    }
    out += "]";
    return out;
}

const JsonValue* find_key(const JsonValue& obj, const std::string& key) {
    auto it = obj.obj_val.find(key);
    return it == obj.obj_val.end() ? nullptr : &it->second;
}

std::string handle_line(std::string_view line, const std::string& mode) {
    const auto t0 = std::chrono::steady_clock::now();
    bool ok = false;
    std::optional<std::string> id_json;
    std::optional<bool> valid_field;
    std::optional<bool> matched_field;
    std::optional<std::string> desc_field;
    std::optional<std::string> parsed_json;
    std::vector<std::string> timestamps;
    std::optional<std::string> error_code;
    std::optional<std::string> error_message;

    try {
        JsonParser parser(line);
        const JsonValue req = parser.parse();
        if (req.type != JsonValue::Type::Object) throw std::runtime_error("Expected JSON object");

        if (const auto* idv = find_key(req, "id")) {
            if (idv->type == JsonValue::Type::String) id_json = json_escape(idv->str_val);
            else if (idv->type == JsonValue::Type::Number) id_json = std::to_string(static_cast<std::int64_t>(idv->num_val));
        }

        const auto* expr_v = find_key(req, "expression");
        if (!expr_v || expr_v->type != JsonValue::Type::String) {
            throw chronobench::CronError("EMPTY_EXPRESSION", "Missing cron expression");
        }
        const std::string& expr = expr_v->str_val;

        const auto* op_v = find_key(req, "operation");
        const std::string op = (op_v && op_v->type == JsonValue::Type::String) ? op_v->str_val : "";

        std::optional<std::string> tz;
        if (const auto* tzv = find_key(req, "timezone"); tzv && tzv->type == JsonValue::Type::String) {
            tz = tzv->str_val;
        }

        std::optional<std::string> ts_raw;
        if (const auto* tsv = find_key(req, "timestamp"); tsv && tsv->type == JsonValue::Type::String) {
            ts_raw = tsv->str_val;
        }

        int count = 1;
        if (const auto* cv = find_key(req, "count"); cv && cv->type == JsonValue::Type::Number) {
            count = static_cast<int>(cv->num_val);
        }

        bool allow_seconds = false;
        bool allow_aliases = false;
        int max_iter = 1000;
        bool use_cache = true;
        if (const auto* ov = find_key(req, "options"); ov && ov->type == JsonValue::Type::Object) {
            if (const auto* v = find_key(*ov, "allowSeconds"); v && v->type == JsonValue::Type::Bool) allow_seconds = v->bool_val;
            if (const auto* v = find_key(*ov, "allowAliases"); v && v->type == JsonValue::Type::Bool) allow_aliases = v->bool_val;
            if (const auto* v = find_key(*ov, "maxIterations"); v && v->type == JsonValue::Type::Number) max_iter = static_cast<int>(v->num_val);
            if (const auto* v = find_key(*ov, "useCache"); v && v->type == JsonValue::Type::Bool) use_cache = v->bool_val;
        }

        const bool is_bl = (mode == "baseline");
        const chronobench::ParseOptions po{allow_seconds, allow_aliases};

        if (op == "validate") {
            ok = true;
            valid_field = is_bl ? chronobench::baseline::is_valid(expr, po) : chronobench::is_valid(expr, po, use_cache);
        } else if (op == "parse") {
            const auto p = is_bl ? chronobench::baseline::parse(expr, po) : chronobench::parse(expr, po, use_cache);
            ok = true;
            std::ostringstream ps;
            ps << "{"
               << "\"minute\":" << json_int_array(p.minute) << ","
               << "\"hour\":" << json_int_array(p.hour) << ","
               << "\"day\":" << json_int_array(p.day) << ","
               << "\"month\":" << json_int_array(p.month) << ","
               << "\"weekday\":" << json_int_array(p.weekday) << ","
               << "\"second\":" << (p.has_seconds ? json_int_array(p.second) : "null") << ","
               << "\"hasSeconds\":" << (p.has_seconds ? "true" : "false") << ","
               << "\"minuteIsWildcard\":" << (p.minute_is_wildcard ? "true" : "false") << ","
               << "\"hourIsWildcard\":" << (p.hour_is_wildcard ? "true" : "false") << ","
               << "\"dayIsWildcard\":" << (p.day_is_wildcard ? "true" : "false") << ","
               << "\"monthIsWildcard\":" << (p.month_is_wildcard ? "true" : "false") << ","
               << "\"weekdayIsWildcard\":" << (p.weekday_is_wildcard ? "true" : "false")
               << "}";
            parsed_json = ps.str();
        } else if (op == "describe") {
            ok = true;
            desc_field = chronobench::describe(expr, po);
        } else if (op == "match" || op == "next" || op == "prev" || op == "next_n" || op == "prev_n") {
            if (!ts_raw.has_value()) {
                throw chronobench::CronError("INVALID_TIMESTAMP", op + " requires timestamp", expr);
            }
            const std::int64_t from_ms = chronobench::parse_iso_timestamp_ms(*ts_raw);
            chronobench::CronOptions co{allow_seconds, allow_aliases, tz, from_ms, max_iter, use_cache};
            if (is_bl) {
                if (op == "match") {
                    ok = true;
                    matched_field = chronobench::baseline::is_match_ms(expr, from_ms, co);
                } else if (op == "next") {
                    ok = true;
                    timestamps.push_back(chronobench::format_utc_iso_ms(chronobench::baseline::next_run_ms(expr, co)));
                } else if (op == "prev") {
                    ok = true;
                    timestamps.push_back(chronobench::format_utc_iso_ms(chronobench::baseline::previous_run_ms(expr, co)));
                } else if (op == "next_n") {
                    ok = true;
                    for (auto v : chronobench::baseline::next_runs_ms(expr, count, co)) {
                        timestamps.push_back(chronobench::format_utc_iso_ms(v));
                    }
                } else {
                    ok = true;
                    for (auto v : chronobench::baseline::previous_runs_ms(expr, count, co)) {
                        timestamps.push_back(chronobench::format_utc_iso_ms(v));
                    }
                }
            } else {
                auto compiled = chronobench::compile(expr, po, use_cache);
                if (op == "match") {
                    ok = true;
                    matched_field = compiled->is_match_ms(from_ms, tz);
                } else if (op == "next") {
                    ok = true;
                    timestamps.push_back(chronobench::format_utc_iso_ms(compiled->next_from_ms(from_ms, tz, max_iter)));
                } else if (op == "prev") {
                    ok = true;
                    timestamps.push_back(chronobench::format_utc_iso_ms(compiled->prev_from_ms(from_ms, tz, max_iter)));
                } else if (op == "next_n") {
                    ok = true;
                    for (auto v : compiled->next_runs_ms(count, from_ms, tz, max_iter)) {
                        timestamps.push_back(chronobench::format_utc_iso_ms(v));
                    }
                } else {
                    ok = true;
                    for (auto v : compiled->prev_runs_ms(count, from_ms, tz, max_iter)) {
                        timestamps.push_back(chronobench::format_utc_iso_ms(v));
                    }
                }
            }
        } else {
            throw chronobench::CronError("INVALID_OPERATION", "Unsupported operation: " + op, expr);
        }
    } catch (const chronobench::CronError& e) {
        ok = false;
        error_code = e.code();
        error_message = e.what();
    } catch (const std::exception& e) {
        ok = false;
        error_code = "INTERNAL_ERROR";
        error_message = e.what();
    }

    const double elapsed_us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
    std::ostringstream out;
    out << "{";
    if (id_json.has_value()) out << "\"id\":" << *id_json << ",";
    out << "\"ok\":" << (ok ? "true" : "false") << ",";
    out << "\"timestamps\":" << json_str_array(timestamps) << ",";
    if (valid_field.has_value()) out << "\"valid\":" << (*valid_field ? "true" : "false") << ",";
    if (matched_field.has_value()) out << "\"matched\":" << (*matched_field ? "true" : "false") << ",";
    if (desc_field.has_value()) out << "\"description\":" << json_escape(*desc_field) << ",";
    if (parsed_json.has_value()) out << "\"parsed\":" << *parsed_json << ",";
    out << "\"error_code\":" << (error_code ? json_escape(*error_code) : "null") << ",";
    out << "\"error_message\":" << (error_message ? json_escape(*error_message) : "null") << ",";
    out << "\"metadata\":{\"language\":\"cpp\",\"mode\":" << json_escape(mode)
        << ",\"elapsed_us\":" << elapsed_us << "}}";
    return out.str();
}

} // namespace

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);

    std::string mode = "optimized";
    for (int i = 1; i < argc; ++i) {
        std::string_view arg(argv[i]);
        if (arg == "--mode" && i + 1 < argc) {
            std::string m(argv[++i]);
            if (m == "baseline" || m == "optimized") mode = std::move(m);
        }
    }

    std::string line;
    while (std::getline(std::cin, line)) {
        bool all_ws = true;
        for (char c : line) if (!std::isspace(static_cast<unsigned char>(c))) { all_ws = false; break; }
        if (all_ws) continue;
        std::cout << handle_line(line, mode) << '\n';
    }
    return 0;
}
