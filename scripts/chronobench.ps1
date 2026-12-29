param(
    [ValidateSet("build", "test", "test-extended", "differential-test", "benchmark", "evaluate", "report")]
    [string]$Task = "test"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Pytest = Join-Path $Root ".venv\Scripts\pytest.exe"
$Ruff = Join-Path $Root ".venv\Scripts\ruff.exe"
$env:PATH = "C:\msys64\ucrt64\bin;" + $env:PATH

function Invoke-Build {
    Push-Location "$Root\implementations\typescript"
    npm run build
    Pop-Location
    $cpp = "$Root\implementations\cpp"
    New-Item -ItemType Directory -Force "$cpp\build" | Out-Null
    & g++ -std=c++20 -O3 -Wall -Wextra -Wpedantic -I"$cpp\include" -c "$cpp\src\cron.cpp" -o "$cpp\build\cron.o"
    & g++ -std=c++20 -O3 -Wall -Wextra -Wpedantic -I"$cpp\include" "$cpp\build\cron.o" "$cpp\src\cli.cpp" -o "$cpp\build\chronobench_cli.exe" -pthread
    & g++ -std=c++20 -O3 -Wall -Wextra -Wpedantic -I"$cpp\include" "$cpp\build\cron.o" "$cpp\src\bench_cli.cpp" -o "$cpp\build\chronobench_bench.exe" -pthread
    & g++ -std=c++20 -O2 -Wall -Wextra -I"$cpp\include" "$cpp\build\cron.o" "$cpp\tests\test_cron.cpp" -o "$cpp\build\chronobench_tests.exe" -pthread
}

switch ($Task) {
    "build" { Invoke-Build }
    "test" {
        Push-Location "$Root\implementations\typescript"
        npm run typecheck; npm test
        Pop-Location
        & $Pytest "$Root\implementations\python\tests" -v
        & "$Root\implementations\cpp\build\chronobench_tests.exe"
    }
    "test-extended" {
        & $Py "$Root\differential_testing\runner.py" --count 10000 --seed 20261229 --no-minimize
        & $Py "$Root\evaluation\evaluator.py" --mode calibrate
    }
    "differential-test" { & $Py "$Root\differential_testing\runner.py" --count 10000 --seed 20261229 }
    "benchmark" { & $Py "$Root\benchmarks\run_benchmarks.py" }
    "evaluate" { & $Py "$Root\evaluation\evaluator.py" --mode calibrate }
    "report" {
        & $Py "$Root\differential_testing\runner.py" --count 10000 --seed 20261229 --no-minimize
        & $Py "$Root\benchmarks\run_benchmarks.py"
        & $Py "$Root\evaluation\evaluator.py" --mode calibrate
    }
}
