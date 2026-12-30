"""Exercise the ASGI stream directly, including requests with dishonest lengths."""
import asyncio

import pytest
from fastapi import HTTPException, Request

from fixin.upload_guard import read_upload

TYPE = b'multipart/form-data; boundary="scope"'
END = b'--scope--\r\n'
FILE = b'--scope\r\nContent-Disposition: form-data; name="file"; filename="private.csv"\r\n\r\nt,v\r\n'


def field(name, value):
    return f'--scope\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()


def upload(*chunks, size=None, media=TYPE):
    headers = [(b"content-type", media),
               (b"content-length", size if size is not None else str(sum(map(len, chunks))).encode())]
    parts = iter(enumerate(chunks))

    async def receive():
        i, body = next(parts)
        return {"type": "http.request", "body": body, "more_body": i < len(chunks) - 1}

    request = Request({"type": "http", "headers": headers}, receive)
    return asyncio.run(read_upload(request))


def test_chunk_boundaries_and_unicode():
    x = "时" * 80
    body = field("x", x) + FILE + field("y", "V") + END
    assert upload(*(body[i:i + 3] for i in range(0, len(body), 3))) == (b"t,v", "private.csv", x, "V")


@pytest.mark.parametrize("body, status", [
    (FILE + FILE + END, 400),
    (FILE + field("x", "t") + field("x", "t") + END, 400),
    (FILE + field("other", "t") + END, 400),
    (field("file", "t") + END, 400),
    (FILE + field("x", "t"), 400),  # complete file but no closing boundary
    (FILE.replace(b"form-data", b"attachment") + END, 400),
    (FILE + field("x", "a" * 81) + END, 422),
    (field("y", "a" * 321) + FILE + END, 422),
    (FILE + field("y", "a\x00b") + END, 422),
])
def test_invalid_fields(body, status):
    with pytest.raises(HTTPException) as error:
        upload(body)
    assert error.value.status_code == status
    assert "private.csv" not in error.value.detail


@pytest.mark.parametrize("options,status", [
    (dict(size=b"1"), 400),
    (dict(size=b"-5"), 400),
    (dict(size=b"\xb2"), 400),
    (dict(media=b"text/plain"), 415),
    (dict(media=b"multipart/form-data"), 400),
    (dict(media=b"multipart/form-data; boundary=" + b"a"*71), 400),
])
def test_invalid_headers(options, status):
    with pytest.raises(HTTPException) as error:
        upload(FILE + END, **options)
    assert error.value.status_code == status


def test_actual_stream_size_limited_even_if_header_lies():
    with pytest.raises(HTTPException) as error:
        upload(FILE, b"a" * (6 * 1024 * 1024), END, size=b"100")
    assert error.value.status_code == 413
