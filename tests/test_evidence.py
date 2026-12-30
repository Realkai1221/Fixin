"""Offline checks for attribution, evidence selection and escalation."""
import json
from pathlib import Path

import pytest

from fixin import models
from fixin.diagnose import Question, diagnose, select_evidence

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "data/library.json").read_text(encoding="utf-8"))
MANUAL = [r for r in ROWS if r["kind"] == "manual"]
CASES = [r for r in ROWS if r["kind"] == "case"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("FIXIN_PROVIDER","off")


@pytest.mark.parametrize("row", MANUAL, ids=lambda r:r["title"])
def test_manual_question_recovers_exact_citation(row):
    result = diagnose(Question(**row), ROWS)
    assert result["kind"] == "guide"
    assert result["sources"][0]["id"] == row["id"]
    assert result["body"] == row["answer"]


@pytest.mark.parametrize("row", CASES, ids=lambda r:r["title"])
def test_external_cases_are_not_lab_approvals(row):
    result = diagnose(Question(**row), ROWS)
    assert result["kind"] in ("comparison","refer")
    if result["kind"] == "comparison":
        assert result["sources"][0]["id"] == row["id"]


def test_guardrails_and_clarification():
    q = Question(instrument="awg", model="AWG5000",question="2 Vpp 实测 4 Vpp")
    assert diagnose(q,ROWS)["prompt"]["key"] == "setup"
    q.setup = "yes"
    assert diagnose(q,ROWS)["prompt"]["key"] == "load"
    q.load = "matched"
    assert diagnose(q,ROWS)["kind"] == "refer"
    q.load = "high"
    assert "4 Vpp" in diagnose(q,ROWS)["body"]
    q.context = "出现火花"
    assert not diagnose(q,ROWS)["sources"]
    q = Question(instrument="hall",model="DH4512NJ",question="四次换向怎么计算霍尔电压？")
    assert diagnose(q,ROWS)["prompt"]["key"] == "origin"
    q.origin = "hardware"
    assert diagnose(q,ROWS)["kind"] == "refer"
    q.origin = "simulation"
    assert diagnose(q,ROWS)["sources"][0]["kind"] == "simulation"
    q.model = "Other998"
    assert diagnose(q,ROWS)["kind"] == "refer"


def test_no_fabricated_measurement_or_remote_disclosure(monkeypatch):
    row = MANUAL[0]
    q = Question(**row)
    monkeypatch.setattr(models,"info",lambda: {"available":True,"external":False})
    monkeypatch.setattr(models,"respond",lambda *args:"Make it 4000 V")
    assert select_evidence(q,[row]) == (row,"retrieval")
    monkeypatch.setattr(models,"info",lambda: {"available":True,"external":True})
    monkeypatch.setattr(models,"respond",lambda *args:pytest.fail("unexpected transmission"))
    assert select_evidence(q,[row]) == (row,"retrieval")
    q.allow_external=True
    private = dict(row,kind="approved")
    assert select_evidence(q,[private]) == (private,"retrieval")


def test_traceable_public_sources():
    from PIL import Image
    assert len({r["id"] for r in ROWS}) == len(ROWS)
    topics = [r["source_url"] for r in ROWS if r["kind"] in ("question","case","reference")]
    assert all(topics) and len(set(topics)) == len(topics)
    assert all(r["conditions"] and r["evidence"] and r["role_basis"] for r in CASES)
    assert len({r["source_url"] for r in MANUAL}) == 6
    assert all(r["source_url"].startswith("https://") and r["pdf_page"] >= 1 for r in MANUAL)
    for row in ROWS:
        if row.get("image"):
            assert row["media_url"].startswith(("https://", "http://"))
            image = ROOT / "data" / row["image"].lstrip("/")
            assert image.parent == ROOT / "data/evidence"
            if image.is_file():
                with Image.open(image) as img:
                    img.verify()
