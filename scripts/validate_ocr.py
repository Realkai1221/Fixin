"""Score the local image reader against generated screen labels, without a language model."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.samples import generate


def normalized(label, value):
    # Do not fold SI prefix case, change digits, round readings or infer a missing sign.
    text = "".join(value.split()).replace("−", "-").replace("µ", "μ")
    if label == "探头倍率":
        return text.upper().replace("×", "X")
    if label == "阻抗":
        return re.sub(r"(?:[Oo][Hh][Mm][Ss]?|Ω)$", "Ω", text)
    return text


def read_cases(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("synthetic") is not True:
        raise ValueError("Use a synthetic manifest created by scripts/samples.py")
    images = [r for r in manifest["samples"] if r["kind"] == "image"]
    if not images or len({r["file"] for r in images}) != len(images):
        raise ValueError("Expected distinct synthetic image filenames")
    for row in images:
        path = folder / row["file"]
        if path.name != row["file"] or path.is_symlink() or path.stat().st_size > 5 * 1024**2:
            raise ValueError("Invalid image fixture path or size")
        pixels = path.read_bytes()
        if sha256(pixels).hexdigest() != row["sha256"]:
            raise ValueError("Image changed after fixture generation")
        yield row, pixels


def score(rows):
    from fixin.vision import inspect_image

    metrics = defaultdict(lambda: defaultdict(Counter))
    engines = Counter()
    misses = {}
    seconds = 0.0
    for row, pixels in rows:
        started = perf_counter()
        result = inspect_image(pixels)
        seconds += perf_counter() - started
        engines.update(result["methods"])
        counts = metrics[row["subset"]]
        actual = defaultdict(set)
        for key in ("instrument", "model"):
            if result.get(key):
                actual[key].add(normalized(key, result[key]))
        for item in result["fields"]:
            label = item["label"]
            if label != "厂商":
                actual[label].add(normalized(label, item["value"]))

        failures = []
        targets = {"instrument": row["instrument"], "model": row["model"], **row["expected"]}
        for key, expected in targets.items():
            values = actual.pop(key, set())
            status = "correct" if values == {normalized(key, expected)} else "wrong"
            if not values:
                status = "missing"
            groups = [key] if key in ("instrument", "model") else [key, "parameters"]
            for group in groups:
                counts[group]["total"] += 1
                counts[group][status] += 1
            if status != "correct":
                failures.append(key)
        if actual:
            counts["additional_labels"]["total"] += len(actual)
            failures.extend("+" + key for key in actual)
        counts["screens"]["total"] += 1
        counts["screens"]["correct"] += int(not failures)
        if failures:
            misses[row["file"]] = failures
    for counts in metrics.values():
        for key, summary in counts.items():
            if key not in ("screens", "additional_labels"):
                for status in ("correct", "wrong", "missing"):
                    summary.setdefault(status, 0)
    return {"synthetic": True, "engines": engines, "ocr_seconds": round(seconds, 2),
            "subsets": metrics, "misses": misses}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", help="Optional scripts/samples.py output")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="fixin-ocr-") as temp:
        os.environ.pop("FIXIN_DATABASE_URL", None)
        os.environ.update(FIXIN_PROVIDER="off", FIXIN_DATA_DIR=str(Path(temp) / "db"))
        folder = args.directory or Path(temp) / "fixtures"
        if not args.directory:
            generate(folder, kind="image")
        from fixin.analysis_errors import Unavailable
        try:
            result = score(read_cases(folder))
        except Unavailable as exc:
            print(json.dumps({"status": "unavailable", "reason": str(exc)}, ensure_ascii=False))
            return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
