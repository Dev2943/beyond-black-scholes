"""Fail unless the running interpreter matches the expected major.minor version.

Used by CI so that a matrix job named "3.13" cannot silently run on 3.12.
Usage: python scripts/assert_python.py 3.13
"""

import sys

expected = sys.argv[1]
actual = f"{sys.version_info.major}.{sys.version_info.minor}"
print(f"expected Python {expected}; running {sys.version.split()[0]} at {sys.executable}")
if actual != expected:
    sys.exit(f"interpreter mismatch: expected {expected}, got {actual}")
