"""Locally cross-check documented CSVs from Zenodo 23364335, v1.0 (see docs/samples.md)."""
import argparse
import csv
import hashlib
import io
import math
from pathlib import Path
import sys
import zipfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fixin.science import inspect_data


SHA256 = "c0db0d718fb5dde63dd301cca723d5d287d625bbaaec8a458d53caafe0f6e6fc"


def check(path: Path):
    # Only examine the known archive, in memory. Never extract it or run its scripts.
    with path.open("rb") as stream:
        archive = stream.read(400_000)
        if stream.read(1) or hashlib.sha256(archive).hexdigest() != SHA256:
            raise ValueError("Expected the original Zenodo 23364335 v1.0 ZIP.")
    total = 0
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        files = [f for f in z.namelist() if f.startswith("01_original_oscilloscope/") and f.endswith(".csv")]
        for name in files:
            data = z.read(name)
            header, *rows = csv.reader(data.decode("utf-8-sig").splitlines())
            xs, ys = zip(*[tuple(map(float, pair)) for pair in rows])
            result = inspect_data(data, ".csv")
            metrics = {m["label"]: m["value"] for m in result["metrics"]}
            if (result["columns"] != header or int(metrics["样本数"]) != len(rows)
                    or result.get("spectrum") or not any("等间隔" in w for w in result["warnings"])
                    or len({round(b - a, 6) for a, b in zip(xs, xs[1:])}) < 2):
                raise ValueError(f"Unexpected axes, count or handling of uneven sampling in {name}")
            targets = {"均值": math.fsum(ys) / len(ys), "峰峰值": max(ys) - min(ys),
                       "有效值 (RMS)": math.sqrt(math.fsum(y * y for y in ys) / len(ys))}
            for label, expected in targets.items():
                actual, unit = metrics[label].split()
                if unit != header[1].split("/")[-1] or not math.isclose(float(actual), expected, rel_tol=1e-7):
                    raise ValueError(f"Unexpected {label} in {name}")
            total += len(rows)
    if (len(files), total) != (18, 33_870):
        raise ValueError("Incomplete set of input traces")
    print(f"{len(files)} CSVs, {total} samples checked. Uneven sampling, no FFT.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    check(parser.parse_args().archive)
