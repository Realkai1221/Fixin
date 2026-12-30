"""Render fictional readouts from explicit labels. No photos or vendor UI assets."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _readout(i):
    n, family = divmod(i, 3)
    if family == 0:
        return "scope", "Tektronix", "TBS1000B", [
            ("电压刻度", "Vertical", ("500 mV", "1 V", "200 mV", "2 V", "100 mV")[n % 5] + "/div"),
            ("时基", "Horizontal", ("1", "2", "5", "10", "20", "50", "100")[n % 7] + " ms/div"),
            ("探头倍率", "Probe", ("10X", "1X", "100X")[n % 3]),
        ]
    if family == 1:
        return "awg", "Tektronix", "AWG5000", [
            ("频率", "Frequency", f"{n + 1} kHz"),
            ("峰峰值", "Amplitude", f"{(n % 9 + 2) / 10:.1f} Vpp"),
            ("阻抗", "Load", "50 Ohm"),
        ]
    sign = -1 if n % 4 >= 2 else 1
    if n % 2:
        field = "电流", "Current", f"{sign * (11000 + n * 357) / 1000:.3f} mA"
    else:
        field = "电压", "Voltage", f"{sign * (1234 + n * 71) / 1000:.3f} V"
    return "dmm", "Keithley", "DMM6500", [field]


def generate(out: Path) -> list[dict]:
    """Render 80 clean screens and 20 smaller, slightly tilted and blurred ones."""
    out.mkdir(parents=True, exist_ok=True)
    fonts = {size: ImageFont.load_default(size) for size in (24, 44, 54, 68)}
    records = []
    for i in range(100):
        instrument, brand, model, fields = _readout(i)
        bg, fg, accent = (("#092530", "#effbff", "#79ecce") if i % 2 else
                          ("#f8fbfd", "#172d3b", "#00605e"))
        screen = Image.new("RGB", (1000, 480), bg)
        draw = ImageDraw.Draw(screen)
        draw.text((50, 38), f"{brand} {model}", fg, fonts[44])
        draw.text((948, 56), "SYNTHETIC", accent, fonts[24], anchor="rm")
        draw.line((50, 120, 950, 120), accent, 3)
        for j, (_, label, value) in enumerate(fields):
            y = 282 + 98 * (j - (len(fields) - 1) / 2)
            draw.text((50, y), f"{label}: {value}", fg, fonts[68 if len(fields) == 1 else 54], anchor="lm")
        challenge = i >= 80
        if challenge:
            angle = (-3, 2, -2, 3)[i % 4]
            screen = screen.resize((500, 240), Image.Resampling.LANCZOS)
            screen = screen.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor=bg)
            screen = screen.filter(ImageFilter.GaussianBlur(0.75))
        name = f"screen-{i + 1:03}.png"
        screen.save(out / name)
        records.append({
            "file": name, "subset": "challenge" if challenge else "clean",
            "instrument": instrument, "model": model,
            "expected": {key: value for key, _, value in fields},
        })
    return records
