"""Synthetic, isolated bibliographic API fixtures. Never contact a remote service."""

import asyncio

import pytest

from fixin.research_net import CROSSREF, EUROPE_PMC, ResearchError
from fixin.research_papers import search


def lookup(provider, payload):
    calls = []

    async def get_json(url, params):
        calls.append((url, params))
        return payload

    return asyncio.run(search(provider, "test scope", get_json)), calls


def test_crossref_metadata_and_doi():
    row = {
        "title": ["Test <i>trace</i> &amp; &lt;b&gt;calibration&lt;/b&gt;"],
        "author": [{"given": "Test", "family": "Person"}, {"name": "Synthetic lab"}],
        "container-title": ["Sample journal"], "issued": {"date-parts": [[2025, 1, 2]]},
        "DOI": "10.1234/Scope?#", "URL": "https://wrong.invalid/", "abstract": "ignored",
    }
    hits, calls = lookup("crossref", {"message": {"items": [row, {**row, "DOI": "10.1234/scope?#"}]}})
    assert hits == [dict(title="Test trace & calibration", authors="Test Person, Synthetic lab",
                         venue="Sample journal", year="2025", doi="10.1234/Scope?#",
                         url="https://doi.org/10.1234/Scope%3F%23")]
    assert calls == [(CROSSREF, {"query.title": "test scope", "rows": 6,
                                 "select": "title,DOI,issued,author,container-title"})]


def test_europepmc_identifiers_and_fallback():
    rows = [
        {"title": "Scope", "doi": "10.1234/item", "pubYear": "2023", "authorString": "A, B",
         "journalTitle": "Example", "abstractText": "ignored"},
        {"title": "Sample", "id": "42", "source": "MED", "pubYear": ["2000"]},
        {"title": "Skipped", "id": "../", "source": "MED"},
        {"title": "Skipped", "id": "42", "source": "MED?"},
    ]
    hits, calls = lookup("europepmc", {"resultList": {"result": rows}})
    assert hits == [dict(title="Scope", doi="10.1234/item", url="https://doi.org/10.1234/item",
                         year="2023", authors="A, B", venue="Example"),
                    dict(title="Sample", url="https://europepmc.org/article/MED/42")]
    assert calls == [(EUROPE_PMC, {"query": "test scope", "format": "json",
                                  "pageSize": 6, "resultType": "lite"})]


@pytest.mark.parametrize(("name", "payload"), [
    ("crossref", {"message": {"items": "wrong"}}),
    ("crossref", {"status": "error", "message": {"items": []}}),
    ("europepmc", {"resultList": None}),
    ("europepmc", {"error": "ignored", "resultList": {"result": []}}),
    ("europepmc", []),
])
def test_bad_shape(name, payload):
    with pytest.raises(ResearchError, match="无法解析的数据") as error:
        lookup(name, payload)
    assert error.value.status == 502


def test_unknown_index():
    with pytest.raises(ResearchError) as error:
        lookup("other", {})
    assert error.value.status == 422


def test_unusable_and_partial_records():
    rows = [None, {"title": ["Test"], "DOI": "https://wrong.invalid/a"},
            {"title": ["Test"], "DOI": "10.1234/../test"},
            {"title": [None], "DOI": "10.1234/test"},
            {"title": ["Valid"], "DOI": "10.1234/XYZ", "issued": {}, "author": ["bad"]}]
    hits, _ = lookup("crossref", {"message": {"items": rows}})
    assert hits == [dict(title="Valid", doi="10.1234/XYZ", url="https://doi.org/10.1234/XYZ")]


def test_response_bounds():
    rows = [{"title": ["x" * 1024], "DOI": f"10.1234/{n}"} for n in range(9)]
    hits, _ = lookup("crossref", {"message": {"items": rows}})
    assert len(hits) == 6
    assert all(len(hit["title"]) <= 240 for hit in hits)
    assert lookup("europepmc", {"resultList": {"result": []}})[0] == []
