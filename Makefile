.PHONY: sync lint format typecheck test reference bench check lock-benchmarks studies
sync:            ; uv sync --locked --all-groups
lint:            ; uv run ruff check . && uv run ruff format --check .
format:          ; uv run ruff format . && uv run ruff check --fix .
typecheck:       ; uv run mypy
test:            ; uv run pytest
reference:       ; uv run pytest -m reference
bench:           ; uv run pytest -m benchmark
check: lint typecheck test reference bench
lock-benchmarks: ; uv run python scripts/lock_benchmarks.py
D := docs/phase1ab/data
studies:
	uv run python scripts/phase1ab/accuracy_report.py > $(D)/accuracy_report.json
	uv run python scripts/phase1ab/greeks_fd_sweep.py > $(D)/greeks_fd_summary.json
	uv run python scripts/phase1ab/iv_regression.py > $(D)/iv_regression_summary.json
	uv run python scripts/phase1ab/iv_solver_study.py > $(D)/iv_solver_study.json
	uv run python scripts/phase1ab/merton_benchmark.py > $(D)/merton_benchmark.json
	uv run python scripts/phase1ab/perf.py > $(D)/performance.json
	uv run python scripts/phase1c/crr_studies.py > docs/phase1c/data/crr_studies.json
