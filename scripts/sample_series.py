"""Fifty synthetic laboratory files with analytic or direct sample references."""
import csv
from datetime import datetime
from io import BytesIO
import json
from math import cos, sin, tau
from pathlib import Path
from statistics import fmean, stdev
from zipfile import ZipFile, ZipInfo

from openpyxl import Workbook
from openpyxl.writer.excel import ExcelWriter


def _write(path, headers, rows):
    if path.suffix == ".xlsx":
        book = Workbook()
        book.properties.created = book.properties.modified = datetime(2000, 1, 1)
        book.active.title = "Synthetic"
        book.active.append(headers)
        for row in rows:
            book.active.append(row)
        # Fix workbook and ZIP timestamps so repeat runs have stable checksums.
        buf = BytesIO()
        ExcelWriter(book, ZipFile(buf, "w")).save()
        with ZipFile(buf) as source, ZipFile(path, "w") as target:
            for name in source.namelist():
                target.writestr(ZipInfo(name), source.read(name))
    elif path.suffix == ".json":
        path.write_text(json.dumps([dict(zip(headers, row)) for row in rows]), encoding="utf-8")
    else:
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t" if path.suffix == ".txt" else ",")
            writer.writerow(headers)
            writer.writerows(rows)


def _cases(k):
    # Integer cycles, exact Fourier bins; DC, harmonic and uneven timing challenges.
    for j, name in enumerate(("sine", "offset", "harmonic", "irregular")):
        cycles = 5 + 2*k + j
        rows = []
        for i in range(128):
            t = i + (0.25 if j == 3 and i == 60 else 0)
            theta = tau * cycles * t / 128
            y = (k+1) / 2 * sin(theta)
            y += (0, 0.75, 0.125*cos(2*theta), 0)[j]
            rows.append((t/12800 if j % 2 == 0 else t/12.8, round(y, 10)))
        x = "time_s" if j % 2 == 0 else "Time (ms)"
        extra = {"peak_hz": 100*cycles} if j != 3 else {}
        yield name, "awg" if j < 2 else "scope", j >= 2, (x, "CH1 (V)"), rows, extra

    for j, name in enumerate(("calibration", "inverted")):
        slope, offset = (-1)**j * (1.001 + k/1000), (k+1)/100
        rows = [(x, round(slope*x + offset, 8)) for x in range(-10, 11)]
        yield name, "dmm", bool(j), ("reference (V)", "measured (V)"), rows, {
            "slope": slope, "intercept": offset, "mean_deviation": offset,
        }

    for j, name in enumerate(("steady", "repeat", "spike", "short")):
        n = 8 if j == 3 else 32
        rows = []
        for i in range(n):
            variation = (0, i % 5 - 2, 200 if i == 10+k else 0, i)[j]
            rows.append((i, 2500 + 5*k + variation))
        x = "Time (ms)" if j == 3 else "index"
        yield name, "dmm", j >= 2, (x, "reading (mV)"), rows, {}


def generate(out: Path) -> list[dict]:
    records = []
    for k, ext in enumerate(("csv", "txt", "json", "xlsx")):
        for name, device, challenge, headers, rows, extra in _cases(k):
            path = out / f"synthetic-{name}.{ext}"
            _write(path, headers, rows)
            values = [r[1] for r in rows]
            expected = dict(kind="series", n=len(rows), x=headers[0], y=headers[1],
                            min=min(values), max=max(values), mean=fmean(values),
                            stdev=stdev(values), **extra)
            records.append(dict(file=path.name, subset="challenge" if challenge else "clean",
                                instrument=device, expected=expected))

    codes = ("-113", "-222", "-410", "-102", "-200")
    for i in range(10):
        path = out / f"synthetic-events-{i:02}.log"
        events = [codes[i % 5]]
        if i >= 5:
            events.extend([codes[(i+1) % 5], events[0]])
        lines = ["12:00:00 INFO Synthetic run", '12:00:01 0,"No error"']
        lines += [f'12:00:0{n} {code},"Simulated event"' for n, code in enumerate(events, 2)]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        records.append(dict(file=path.name, subset="challenge" if i >= 5 else "clean",
                            instrument=("scope", "awg", "dmm")[i % 3],
                            expected=dict(kind="log", codes=list(dict.fromkeys(events)),
                                          error_lines=len(events))))
    return records
