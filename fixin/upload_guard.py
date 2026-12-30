"""One in-memory file and two optional column selectors for local inspections."""

import re

from fastapi import HTTPException, Request
from python_multipart.multipart import parse_options_header
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

_BODY_LIMIT = 6 * 1024 * 1024
_FILE_LIMIT = 5 * 1024 * 1024
_INVALID = "请上传一个文件，可同时指定 x、y 数据列。"
_BAD_AXIS = "列名不能包含控制字符或超过 80 个字符。"


class _LocalForm(MultiPartParser):
    # Starlette normally rolls files over 1 MiB to disk. The stream below
    # cannot reach this instance's rollover threshold, even with a false length.
    spool_max_size = _BODY_LIMIT + 1
    complete = False

    def on_headers_finished(self):
        part = self._current_part
        kind, _ = parse_options_header(part.content_disposition)
        if kind != b"form-data" or sum(k == b"content-disposition" for k, _ in part.item_headers) != 1:
            raise HTTPException(400, _INVALID)
        super().on_headers_finished()
        if part.field_name in dict(self.items):
            raise HTTPException(400, _INVALID)
        expected = ("file",) if part.file is not None else ("x", "y")
        if part.field_name not in expected:
            raise HTTPException(400, _INVALID)

    def on_part_data(self, data, start, end):
        part = self._current_part
        if part.file is None and len(part.data) + end - start > 80 * 4:
            raise HTTPException(422, _BAD_AXIS)
        super().on_part_data(data, start, end)

    def on_part_end(self):
        if self._current_part.file is None:
            # Starlette's normal fallback decodes invalid UTF-8 as Latin-1,
            # which can silently select the wrong column.
            name = self._current_part.data.decode("utf-8")
            if len(name) > 80 or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in name):
                raise HTTPException(422, _BAD_AXIS)
        super().on_part_end()

    def on_end(self):
        # python-multipart finalize() alone does not reject every truncated body.
        self.complete = True


async def _bounded(request, declared):
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > _BODY_LIMIT:
            raise HTTPException(413, "上传请求不能超过 6 MiB。")
        yield chunk
    if total != declared:
        raise HTTPException(400, _INVALID)


async def read_upload(request: Request) -> tuple[bytes, str, str, str]:
    sizes = request.headers.getlist("content-length")
    if len(sizes) != 1 or not sizes[0].isascii() or not sizes[0].isdigit() or len(sizes[0]) > 10:
        raise HTTPException(400, _INVALID)
    size = int(sizes[0])
    if size > _BODY_LIMIT:
        raise HTTPException(413, "上传请求不能超过 6 MiB。")
    content_type = request.headers.get("content-type", "")
    if len(content_type) > 1024 or len(request.headers.getlist("content-type")) > 1:
        raise HTTPException(400, _INVALID)
    media, options = parse_options_header(content_type)
    if media != b"multipart/form-data":
        raise HTTPException(415, "请使用文件上传表单。")
    boundary = options.get(b"boundary", b"")
    if not re.fullmatch(rb"[A-Za-z0-9'()+_,./:=? -]{1,70}", boundary) or boundary.endswith(b" "):
        raise HTTPException(400, _INVALID)
    parser = _LocalForm(request.headers, _bounded(request, size), max_files=1, max_fields=2)
    try:
        form = await parser.parse()
    except (MultiPartException, ValueError, ClientDisconnect):
        raise HTTPException(400, _INVALID) from None
    try:
        file = form.get("file")
        if not parser.complete or not isinstance(file, UploadFile) or not file.filename:
            raise HTTPException(400, _INVALID)
        if file.size is None or file.size > _FILE_LIMIT:
            raise HTTPException(413, "文件不能超过 5 MiB。")
        return await file.read(), file.filename, form.get("x", ""), form.get("y", "")
    finally:
        await form.close()
