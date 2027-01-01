"""Shared instrument keys and stricter identity checks for lab-defined equipment."""
from typing import Literal
import unicodedata

from .retrieval import compatible

Instrument = Literal["scope", "awg", "dmm", "hall", "michelson", "custom"]


def _identity(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def matches_model(instrument: Instrument, requested: str, candidate: str) -> bool:
    if instrument == "custom":
        # Two unrelated instruments can share the same short part number.
        name = _identity(requested)
        return name == _identity(candidate) and compatible(name, name)
    return compatible(requested, candidate)


def custom_models(records) -> list[str]:
    """Suggest only names already visible in the current user's library."""
    labels = {}
    for row in records:
        if row["instrument"] == "custom":
            model = row.get("model", "").strip()
            if matches_model("custom", model, model):
                labels.setdefault(_identity(model), model)
    return [labels[key] for key in sorted(labels)[:200]]
