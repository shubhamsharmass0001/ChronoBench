.PHONY: setup build test test-extended differential-test benchmark evaluate report clean

PY := .venv/bin/python
PIP := .venv/bin/pip
PYTEST := .venv/bin/pytest
RUFF := .venv/bin/ruff

setup:
	python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install pytest hypothesis pandas matplotlib tzdata psutil ruff
	$(PIP) install -e implementations/python --no-deps
	cd implementations/typescript && npm ci

build:
	cd implementations/typescript && npm run build
	cmake -S implementations/cpp -B implementations/cpp/build -DCMAKE_BUILD_TYPE=Release
	cmake --build implementations/cpp/build -j

test:
	cd implementations/typescript && npm run typecheck && npm test
	$(PYTEST) implementations/python/tests -v
	./implementations/cpp/build/chronobench_tests
	$(RUFF) check implementations/python/chronobench implementations/python/tests differential_testing evaluation benchmarks

test-extended:
	$(PY) differential_testing/runner.py --count 10000 --seed 20261229 --no-minimize
	$(PY) evaluation/evaluator.py --mode calibrate

differential-test:
	$(PY) differential_testing/runner.py --count 10000 --seed 20261229

benchmark:
	$(PY) benchmarks/run_benchmarks.py

evaluate:
	$(PY) evaluation/evaluator.py --mode calibrate

report: differential-test benchmark evaluate
	@echo "All reports generated under reports/"

clean:
	rm -rf implementations/cpp/build implementations/typescript/dist reports/*.tmp
