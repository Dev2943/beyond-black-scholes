"""OCC option symbology and persistent contract identifiers (Phase 4).

OCC symbol (OSI, 21 characters): the root padded with spaces to 6, expiry ``YYMMDD``, ``C`` or
``P``, and the strike times 1000 as 8 digits, e.g. ``"SPY   271217C00600000"``. Vendors send
compact forms without the padding (``"SPY271217C00600000"``) or with a prefix (``"O:SPY..."``);
:func:`parse_occ` accepts all three.

Why a separate persistent id. The OCC symbol changes when OCC adjusts a contract (a 3-for-2
split turns root ``XYZ`` into ``XYZ1`` with a 150-share deliverable), and strikes change on
whole-number splits. A forecasting target that follows a contract through such an event needs
an identifier that does not. :class:`ContractRegistry` therefore issues

* ``contract_id``: a hash of the terms at first sighting (provider-independent, so two vendors
  quoting the same series map to the same id, and restarts reproduce it), and
* generations: each corporate-action adjustment appends a new generation (new terms, valid from
  the effective date) under the same id. A quote is resolved by its terms *and* its date.

Fungible series share an id: after a 2-for-1 split the adjusted 300-strike contracts become the
standard 150-strike series, and a newly listed 150-strike contract with the same expiry is the
same series, so it resolves to the same id.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from amopt.core.hashing import canonical_sha256
from amopt.data.schema import ContractTerms, Right, SchemaError

__all__ = [
    "ContractGeneration",
    "ContractRegistry",
    "contract_id_for",
    "format_occ",
    "parse_occ",
    "terms_key",
]


def format_occ(root: str, expiry: date, right: Right | str, strike: float) -> str:
    """The 21-character OCC (OSI) symbol."""
    milli = round(strike * 1000)
    if abs(strike * 1000 - milli) > 1e-6 or not 0 < milli < 10**8:
        raise SchemaError(f"strike {strike} cannot be written in OCC symbology")
    if not 1 <= len(root) <= 6:
        raise SchemaError(f"OCC root must have 1-6 characters, got {root!r}")
    return f"{root:<6}{expiry:%y%m%d}{Right(right).value}{milli:08d}"


def parse_occ(symbol: str) -> tuple[str, date, Right, float]:
    """(root, expiry, right, strike) from an OCC symbol, padded or compact, with or without a
    vendor prefix such as ``"O:"``."""
    s = symbol.split(":", 1)[1] if ":" in symbol else symbol
    s = s.rstrip()
    if len(s) < 16:
        raise SchemaError(f"not an OCC symbol: {symbol!r}")
    tail = s[-15:]
    root = s[:-15].strip()
    try:
        expiry = date(2000 + int(tail[0:2]), int(tail[2:4]), int(tail[4:6]))
        right = Right(tail[6])
        strike = int(tail[7:15]) / 1000.0
    except (ValueError, KeyError) as e:
        raise SchemaError(f"not an OCC symbol: {symbol!r} ({e})") from e
    if not 1 <= len(root) <= 6:
        raise SchemaError(f"not an OCC symbol (root): {symbol!r}")
    return root, expiry, right, strike


def terms_key(t: ContractTerms) -> dict[str, Any]:
    """The canonical, hashable description of a series."""
    return {
        "underlying": t.underlying,
        "root": t.root,
        "expiry": t.expiry.isoformat(),
        "right": t.right.value,
        "strike_milli": round(t.strike * 1000),
        "exercise": t.exercise.value,
        "settlement": t.settlement.value,
        "settle_timing": t.settle_timing,
        "multiplier": t.multiplier,
        "deliverable": t.deliverable,
        "adjusted": t.adjusted,
    }


def contract_id_for(t: ContractTerms) -> str:
    """Deterministic id from the terms at first sighting."""
    return "c_" + canonical_sha256(terms_key(t))[:24]


@dataclass(frozen=True, slots=True)
class ContractGeneration:
    contract_id: str
    generation: int
    terms: ContractTerms
    valid_from: date | None  # None: from listing
    valid_to: date | None  # exclusive; None: open-ended
    action_id: str | None  # the corporate action that created this generation
    merged_into: str | None = None  # set when the adjusted terms are an existing series

    def valid_on(self, d: date) -> bool:
        return (self.valid_from is None or d >= self.valid_from) and (
            self.valid_to is None or d < self.valid_to
        )


class ContractRegistry:
    """Contract ids with their adjustment history. Persisted as JSON lines."""

    def __init__(self) -> None:
        self._gens: dict[str, list[ContractGeneration]] = {}
        self._by_terms: dict[str, list[tuple[str, int]]] = {}
        self._aliases: dict[str, str] = {}

    def _index(self, g: ContractGeneration) -> None:
        k = canonical_sha256(terms_key(g.terms))
        self._by_terms.setdefault(k, []).append((g.contract_id, g.generation))

    def _add(self, g: ContractGeneration) -> None:
        gens = self._gens.setdefault(g.contract_id, [])
        if g.generation != len(gens):
            raise SchemaError(f"generations of {g.contract_id} out of order")
        gens.append(g)
        if g.merged_into is None:
            self._index(g)
        else:
            self._aliases[g.contract_id] = g.merged_into

    def generations(self, contract_id: str) -> list[ContractGeneration]:
        return list(self._gens.get(contract_id, []))

    def ids(self) -> list[str]:
        return sorted(self._gens)

    def alias(self, contract_id: str) -> str:
        """The id a contract continues under after an adjustment made it an existing series."""
        return self._aliases.get(contract_id, contract_id)

    def resolve(self, terms: ContractTerms, on: date) -> str:
        """The id of the series with these terms on ``on``; registers a new series if none."""
        k = canonical_sha256(terms_key(terms))
        for cid, gen in self._by_terms.get(k, []):
            if self._gens[cid][gen].valid_on(on):
                return cid
        cid = contract_id_for(terms)
        if cid in self._gens:
            # The terms were seen before but are not valid on this date (a pre-adjustment
            # generation quoted after the effective date): a data error, not a new series.
            raise SchemaError(
                f"terms of {cid} are not valid on {on.isoformat()}: the quote uses terms "
                "superseded by a corporate-action adjustment"
            )
        self._add(ContractGeneration(cid, 0, terms, None, None, None))
        return cid

    def terms_on(self, contract_id: str, on: date) -> ContractTerms:
        for g in self._gens[contract_id]:
            if g.valid_on(on):
                return g.terms
        raise KeyError(f"{contract_id} has no generation valid on {on.isoformat()}")

    def adjust(
        self, contract_id: str, new_terms: ContractTerms, effective: date, action_id: str
    ) -> ContractGeneration:
        """Close the current generation at ``effective`` and open one with ``new_terms``."""
        gens = self._gens[contract_id]
        cur = gens[-1]
        if cur.valid_to is not None:
            raise SchemaError(f"{contract_id} has no open generation")
        if cur.valid_from is not None and effective <= cur.valid_from:
            raise SchemaError("adjustments must be applied in effective-date order")
        if any(g.action_id == action_id for g in gens):
            raise SchemaError(f"action {action_id} already applied to {contract_id}")
        merged: str | None = None
        for cid, gen in self._by_terms.get(canonical_sha256(terms_key(new_terms)), []):
            if cid != contract_id and self._gens[cid][gen].valid_on(effective):
                merged = cid  # fungible with an existing series: keep that series' id
        gens[-1] = replace(cur, valid_to=effective)
        g = ContractGeneration(
            contract_id, len(gens), new_terms, effective, None, action_id, merged
        )
        self._add(g)
        return g

    # ------------------------------------------------------------------ persistence
    def save(self, path: Path) -> None:
        lines = [
            json.dumps(
                {
                    "contract_id": g.contract_id,
                    "generation": g.generation,
                    "terms": terms_key(g.terms),
                    "valid_from": g.valid_from.isoformat() if g.valid_from else None,
                    "valid_to": g.valid_to.isoformat() if g.valid_to else None,
                    "action_id": g.action_id,
                    "merged_into": g.merged_into,
                },
                sort_keys=True,
            )
            for cid in sorted(self._gens)
            for g in self._gens[cid]
        ]
        path.write_text("".join(x + "\n" for x in lines), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> ContractRegistry:
        reg = cls()
        for line in path.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            t = d["terms"]
            terms = ContractTerms(
                t["underlying"],
                t["root"],
                date.fromisoformat(t["expiry"]),
                Right(t["right"]),
                t["strike_milli"] / 1000.0,
                t["exercise"],
                t["settlement"],
                t["settle_timing"],
                t["multiplier"],
                t["deliverable"],
                t["adjusted"],
            )
            reg._add(
                ContractGeneration(
                    d["contract_id"],
                    d["generation"],
                    terms,
                    date.fromisoformat(d["valid_from"]) if d["valid_from"] else None,
                    date.fromisoformat(d["valid_to"]) if d["valid_to"] else None,
                    d["action_id"],
                    d["merged_into"],
                )
            )
        return reg
