"""The demo and generated inputs must remain auditable without lab files."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import pytest

from scripts.sample_public import check
from scripts.samples import generate, waveform_csv


def test_demo_reproduces():
    demo = Path(__file__).resolve().parents[1] / "examples" / "waveform.csv"
    assert demo.read_text(encoding="ascii") == waveform_csv()
    rows = [line.split(",") for line in waveform_csv().splitlines()[1:]]
    assert len(rows) == 256
    assert [float(x) for x, _ in rows] == [i / 32000 for i in range(256)]
    voltages = [float(y) for _, y in rows]
    assert min(voltages) == -2 and max(voltages) == 2
    assert voltages == voltages[:32] * 8


def test_sample_manifest(tmp_path):
    rows = generate(tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["synthetic"] is True and manifest["samples"] == rows
    assert Counter(r["kind"] for r in rows) == {"image": 100, "data": 50, "voice": 50}
    assert len({r["sha256"] for r in rows}) == len(rows)
    for row in rows:
        path = tmp_path / row["file"]
        assert path.parent == tmp_path
        assert sha256(path.read_bytes()).hexdigest() == row["sha256"]
        assert row["subset"] in {"clean", "challenge"} and row["expected"]
    assert Counter(r["language"] for r in rows if r["kind"] == "voice") == {"zh-CN": 25, "en-US": 25}


def test_no_overwrite_or_unverified_archive(tmp_path):
    other = tmp_path / "unknown.zip"
    other.write_bytes(b"keep")
    with pytest.raises(ValueError, match="empty"):
        generate(tmp_path)
    assert other.read_bytes() == b"keep"
    with pytest.raises(ValueError, match="Zenodo"):
        check(other)
