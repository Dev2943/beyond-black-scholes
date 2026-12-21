.PHONY: sync lint format typecheck test reference bench check lock-benchmarks
sync:            ; uv sync --locked --all-groups
lint:            ; uv run ruff check . && uv run ruff format --check .
format:          ; uv run ruff format . && uv run ruff check --fix .
typecheck:       ; uv run mypy
test:            ; uv run pytest
reference:       ; uv run pytest -m reference
bench:           ; uv run pytest -m benchmark
check: lint typecheck test reference bench
lock-benchmarks: ; uv run python scripts/lock_benchmarks.py
