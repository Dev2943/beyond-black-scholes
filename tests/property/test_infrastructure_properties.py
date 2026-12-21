from __future__ import annotations

from typing import Any

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from amopt.core.hashing import canonical_sha256
from amopt.core.seeds import MAX_SEED, generator

json_scalars = (
    st.none()
    | st.booleans()
    | st.integers(-(2**53), 2**53)
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=8)
)
json_values = st.recursive(
    json_scalars,
    lambda c: st.lists(c, max_size=4) | st.dictionaries(st.text(max_size=6), c, max_size=4),
    max_leaves=12,
)


@given(st.dictionaries(st.text(max_size=6), json_values, max_size=6))
def test_canonical_hash_independent_of_insertion_order(d: dict[str, Any]) -> None:
    reversed_d = dict(reversed(list(d.items())))
    assert canonical_sha256(d) == canonical_sha256(reversed_d)


@given(st.integers(0, MAX_SEED), st.text(min_size=1, max_size=20).filter(lambda s: s == s.strip()))
def test_generator_is_a_pure_function_of_seed_and_name(seed: int, name: str) -> None:
    np.testing.assert_array_equal(generator(seed, name).random(3), generator(seed, name).random(3))


@given(st.integers(0, MAX_SEED))
def test_distinct_names_give_distinct_streams(seed: int) -> None:
    assert not np.array_equal(generator(seed, "a").random(4), generator(seed, "b").random(4))
