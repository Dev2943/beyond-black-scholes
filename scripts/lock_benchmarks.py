"""Regenerate benchmarks/register.lock.json after a deliberate, recorded change.

Run only after adding a history line and bumping `revision` for the entry you
changed. The integrity test refuses a register whose entries differ from the
lock, so this script is the one sanctioned way to accept a change.
"""

import json
import sys
from pathlib import Path

from amopt.validation.benchmarks import load_register, lock_payload, validate_register

ROOT = Path(__file__).resolve().parents[1]
entries = load_register(ROOT / "benchmarks" / "register.toml")
problems = validate_register(entries)
if problems:
    sys.exit("register invalid, not locking:\n  " + "\n  ".join(problems))
out = ROOT / "benchmarks" / "register.lock.json"
out.write_text(json.dumps(lock_payload(entries), indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(f"locked {len(entries)} entries -> {out.relative_to(ROOT)}")
