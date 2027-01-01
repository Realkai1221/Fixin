"""Source tiers describe provenance, even when the answer is not applicable."""
from collections import Counter
import json
from pathlib import Path

import pytest

from fixin.trust import decorate

ROWS = json.loads((Path(__file__).resolve().parents[1] / "data/library.json").read_text(encoding="utf-8"))


def test_seed_provenance_inventory():
    counts = Counter()
    for row in ROWS:
        info = decorate(row)["trust"]
        counts[row["kind"], info["tier"]] += 1
        assert all(info[key].strip() for key in ("label", "reason", "retest"))
        if row["kind"] == "manual":
            assert info["tier"] == (2 if row["instrument"] == "hall" else 1)
        if row["kind"] == "case" and row["outcome"] == "requester":
            assert info["tier"] == 3 and "提问者" in info["retest"]
        if row["kind"] == "reference" and row["id"] == "d40ec71719c88f":
            assert info["tier"] == 1  # AWG load FAQ
    assert counts == {
        ("manual", 1): 27, ("manual", 2): 5, ("case", 2): 6, ("case", 3): 11,
        ("reference", 1): 4, ("reference", 3): 11, ("question", 3): 57, ("simulation", None): 2,
    }


@pytest.mark.parametrize("kind, origin, tier", [
    ("curated", "paper", 2), ("curated", "web", 3), ("curated", "manual", None),
    ("document", "paper", 2), ("document", "manual", None), ("document", "note", None),
    ("document", "other", None), ("curated", "unknown", None),
])
def test_publishing_a_supplement_does_not_certify_it(kind, origin, tier):
    source = next(r for r in ROWS if r["kind"] == "manual" and r["instrument"] == "scope")
    row = {**source, "kind": kind, "origin": origin, "trust": {"tier": 1}}
    result = decorate(row)
    assert result["trust"]["tier"] == tier
    assert "待核实" in result["trust"]["retest"]
    assert row["trust"] == {"tier": 1} and decorate(result) == result


def test_approved_case_needs_retest_evidence():
    row = {"kind": "approved", "evidence": "已附原实验复测记录"}
    info = decorate(row)["trust"]
    assert info["tier"] == 1 and "本次仍需验证" in info["retest"]
    assert "trust" not in row
    for missing in ("", None, "  "):
        assert decorate({**row, "evidence": missing})["trust"]["tier"] is None


def test_manufacturer_role_does_not_promote_forums_or_unknown_sources():
    for url in ("https://forums.ni.com/topic", "https://www.tek.com.example.org/en/support/faqs/"):
        reference = {"kind": "reference", "author_role": "manufacturer", "source_url": url}
        assert decorate(reference)["trust"]["tier"] == 3
        assert decorate({**reference, "kind": "manual"})["trust"]["tier"] is None
    for row in ({}, {"kind": "reference", "source_url": None}, {"kind": "other", "trust": {"tier": 1}}):
        assert decorate(row)["trust"]["tier"] is None
