"""Opt in with FIXIN_TEST_VISION=1 on a machine with a local OCR engine.

These clean synthetic displays check the real image-to-fields path. They are
not photographs or a measure of recognition accuracy on lab equipment.
"""
from io import BytesIO
import os

from PIL import Image, ImageDraw, ImageFont
import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("FIXIN_TEST_VISION") != "1",
    reason="set FIXIN_TEST_VISION=1 to run local OCR",
)


def _display(name, readings):
    image = Image.new("RGB", (960, 136 + 88 * len(readings)), "#122332")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=44)
    draw.text((48, 32), name, font=font, fill="white")
    draw.line((48, 102, 912, 102), fill="#546c80", width=2)
    for i, (label, value) in enumerate(readings):
        draw.text((48, 126 + 88 * i), f"{label}   {value}", font=font, fill="#98ffdd")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("device,name,readings", [
    ("awg", "Tektronix AWG5000", [("Frequency", "5 kHz"), ("Amplitude", "2 Vpp")]),
    ("scope", "Tektronix TBS1000B", [("CH1", "500 mV/div"), ("Time", "2 ms/div")]),
    ("dmm", "Keithley DMM6500", [("DC Voltage", "12.34 V")]),
], ids=["waveform-generator", "oscilloscope", "multimeter"])
def test_instrument_display(device, name, readings):
    from fixin.vision import inspect_image

    result = inspect_image(_display(name, readings))
    assert result["kind"] == "image"
    assert result.get("instrument") == device, result
    assert name.split()[-1] in result.get("model", ""), result
    values = {"".join(field["value"].split()) for field in result["fields"]}
    for _, value in readings:
        assert value.replace(" ", "") in values, result
