"""Exercise all five data formats with the release validation corpus."""
from scripts.samples import generate
from scripts.validate_series import read_cases, score


def test_synthetic_default_analysis(tmp_path):
    generate(tmp_path, kind="data")
    summary = score(read_cases(tmp_path))
    assert not summary["failures"], summary
    assert summary["formats"] == {
        ext: {"passed": 10, "total": 10} for ext in (".csv", ".txt", ".json", ".xlsx", ".log")
    }
    # Ensure the corpus continues to check proper abstention as well as correct peak recovery.
    assert summary["checks"]["peak_hz"]["total"] == 12
    assert summary["checks"]["skipped_fft"]["total"] == 28
