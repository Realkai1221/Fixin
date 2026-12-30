"""Deterministic image validation and local OCR boundary checks."""
from io import BytesIO
import subprocess

from PIL import Image
import pytest

from fixin import vision


def picture(fmt="PNG", size=(32, 16), mode="RGB", **options):
    data = BytesIO()
    Image.new(mode, size).save(data, fmt, **options)
    return data.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_screen_in_memory(fmt, monkeypatch):
    exif = Image.Exif()
    exif[270] = "private"
    exif[274] = 6  # rotate portrait

    def recognize(data):
        with Image.open(BytesIO(data)) as im:
            assert im.format == "PNG" and im.mode == "RGB"
            assert im.size == (16, 32)
            assert not im.getexif() and b"private" not in data
        return "Keithley DMM6500\n12.34 V\n", "test"

    monkeypatch.setattr(vision, "_recognize", recognize)
    result = vision.inspect_image(picture(fmt, exif=exif.tobytes()))
    assert result["kind"] == "image" and result["instrument"] == "dmm"
    assert result["model"] == "DMM6500" and result["warnings"]
    assert any(field["value"].replace(" ", "") == "12.34V" for field in result["fields"])


def test_hidden_pixels_and_long_images():
    with Image.open(BytesIO(vision._pixels(picture(mode="RGBA", size=(4000, 16))))) as im:
        assert max(im.size) == 3072 and im.getpixel((0, 0)) == (255, 255, 255)


def test_invalid_images_do_not_run_ocr(monkeypatch):
    monkeypatch.setattr(vision, "_recognize", lambda data: pytest.fail("invalid image reached OCR"))
    frames = [Image.new("RGB", (10, 10), "red")]
    for bad in [b"broken", picture("GIF"), picture(size=(8193, 2)),
                picture(save_all=True, append_images=frames), b"x" * (5 * 1024**2 + 1)]:
        with pytest.raises(ValueError):
            vision.inspect_image(bad)


def test_no_guessed_or_cut_readings(monkeypatch):
    for raw in ("", " " * 30, "x" * 4001, "TBS1000B\n" + "x" * 3986 + " 1.2 Vpp"):
        monkeypatch.setattr(vision, "_recognize", lambda data: (raw, "local"))
        result = vision.inspect_image(picture())
        assert result["fields"] == [] and result["warnings"]
        assert result["text"] in ("", "TBS1000B")


def test_unavailable_engine(monkeypatch):
    monkeypatch.setenv("FIXIN_OCR", "off")
    monkeypatch.setattr(vision, "_local", lambda *args: pytest.fail("OCR was disabled"))
    with pytest.raises(RuntimeError, match="手动填写"):
        vision.inspect_image(picture())
    monkeypatch.delenv("FIXIN_OCR")
    monkeypatch.setenv("FIXIN_VISION_BIN", "/example/helper")
    monkeypatch.setattr(vision.shutil, "which", lambda cmd: None)

    def timeout(*args):
        raise subprocess.TimeoutExpired("private", 25)

    monkeypatch.setattr(vision, "_local", timeout)
    with pytest.raises(RuntimeError, match="手动填写") as caught:
        vision.inspect_image(picture())
    assert "private" not in str(caught.value)


def test_local_fallback(monkeypatch):
    monkeypatch.delenv("FIXIN_OCR", raising=False)
    monkeypatch.setenv("FIXIN_VISION_BIN", "/example/helper")
    monkeypatch.setattr(vision.shutil, "which", lambda cmd: "/example/tesseract")

    def run(command, data):
        if str(command[0]) == "/example/helper":
            raise OSError
        if "--list-langs" in command:
            return "eng\nchi_sim\n"
        assert "eng+chi_sim" in command and data == b"pixels"
        return "示波器"

    monkeypatch.setattr(vision, "_local", run)
    text, method = vision._recognize(b"pixels")
    assert text == "示波器" and "Tesseract" in method


def test_warning_beyond_excerpt_reaches_review(monkeypatch):
    from fixin.diagnose import Question, diagnose

    screen = "TBS1000B\n" + "x" * 4100 + "\nHIGH_VOLTAGE"
    monkeypatch.setattr(vision, "_recognize", lambda data: (screen, "local"))
    result = vision.inspect_image(picture())
    summary = result["fields"][0]["value"]
    assert "安全风险" in summary and "HIGH_VOLTAGE" not in result["text"]
    q = Question(instrument="scope", question="探头读数",
                 observations=[{"source": "image", "summary": summary}])
    assert "现场" in diagnose(q, [])["title"]
