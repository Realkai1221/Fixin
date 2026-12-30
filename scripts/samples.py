"""Generate Fixin's synthetic checks in a fresh directory. No lab data or network."""
import argparse
from hashlib import sha256
from importlib import import_module
import json
from math import sin, tau
from pathlib import Path


GENERATORS = {"image": "sample_screens", "data": "sample_series", "voice": "sample_voice"}


def waveform_csv() -> str:
    """256 samples, 32 kSa/s. Repeat one exact 1 kHz cycle without a duplicate endpoint."""
    cycle = [round(2 * sin(tau * i / 32), 8) for i in range(32)]
    return "time_s,voltage_V\n" + "".join(
        f"{i / 32000:.8f},{cycle[i % 32]:.8f}\n" for i in range(256)
    )


def generate(out: Path, kind: str = "all") -> list[dict]:
    """Return the ground truth rows, each relative to the flat output directory."""
    if kind not in (*GENERATORS, "all"):
        raise ValueError("Unknown fixture kind")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Choose a new or empty output directory.")
    records = []
    for key, name in GENERATORS.items():
        if kind in (key, "all"):
            module = import_module(f"{__package__}.{name}" if __package__ else name)
            for row in module.generate(out):
                path = out / row["file"]
                records.append(dict(row, kind=key, sha256=sha256(path.read_bytes()).hexdigest()))
    manifest = {
        "synthetic": True,
        "description": "Fixin simulated inputs only. Voice files are reading prompts, not audio.",
        "samples": records,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="A new or empty directory")
    parser.add_argument("--kind", choices=["all", *GENERATORS], default="all")
    args = parser.parse_args()
    try:
        rows = generate(args.out, args.kind)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"{len(rows)} synthetic fixtures. Manifest at {args.out / 'manifest.json'}")
