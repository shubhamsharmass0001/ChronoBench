#include <iostream>
#include <string>

// STARTER (incomplete/failing): always returns INVALID_FIELD_COUNT.
int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty()) continue;
        std::cout << "{\"ok\":false,\"error_code\":\"INVALID_FIELD_COUNT\"}\n";
    }
    return 0;
}
