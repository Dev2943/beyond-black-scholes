"""Superseded after the PR #12 audit (C): the Phase 8 and Phase 9 real-data entry points used
different registry and report paths, and their documentation disagreed with the validator.

Use the single real-data workflow instead (docs/real-data/workflow.md):

    uv run --no-sync python scripts/real/research.py --help
"""

import sys

if __name__ == "__main__":
    sys.exit(
        "scripts/phase8/real_data_research.py is superseded: use scripts/real/research.py "
        "(docs/real-data/workflow.md)"
    )
