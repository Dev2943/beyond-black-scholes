"""Benchmark register change control (runs in the default suite)."""

from __future__ import annotations

from pathlib import Path

from amopt.validation.benchmarks import check_lock, load_register, validate_register

ROOT = Path(__file__).resolve().parents[2]
REG = load_register(ROOT / "benchmarks" / "register.toml")


def test_register_is_internally_consistent() -> None:
    assert validate_register(REG) == []


def test_register_matches_lock_file() -> None:
    assert check_lock(REG, ROOT / "benchmarks" / "register.lock.json") == []
