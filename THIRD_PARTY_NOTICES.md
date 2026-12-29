# Third-Party Notices and Attribution

ChronoBench is an independent cross-language implementation, optimization, differential testing, and AI coding agent evaluation framework inspired by and behaviorally aligned with **cron-fast**.

## Reference Project

- **Project**: `cron-fast` (v3.18.0)
- **Repository**: https://github.com/kbilkis/cron-fast
- **Author**: Kasparas Bilkis
- **License**: MIT License

The original MIT License notice for `cron-fast` is preserved below:

```text
MIT License

Copyright (c) 2026 Kasparas Bilkis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Runtime Dependencies & Standards

- **TypeScript**: Node.js `Intl.DateTimeFormat` (IANA tzdata shipped by ICU/V8), TypeScript, Vitest, fast-check (property-based testing where used).
- **Python**: Standard library `zoneinfo` (PEP 615) backed by system tzdata or `tzdata` PyPI package (Apache-2.0), `pytest`, `hypothesis`, `pandas`, `matplotlib`.
- **C++20**: Standard library `<chrono>` IANA timezone database (`std::chrono::locate_zone`, `std::chrono::zoned_time`), GoogleTest (BSD-3-Clause; optional/vendored or CMake FetchContent, plus standalone test harness fallback).
- **Calendar Arithmetic**: Civil/epoch-day conversion uses Howard Hinnant's public-domain Gregorian calendar algorithms (`days_from_civil` / `civil_from_days`).
