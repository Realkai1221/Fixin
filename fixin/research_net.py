"""Narrow, read-only HTTP client for the supplemental literature and web indexes."""

import json
import math
import threading
import time
import zlib

import anyio
import httpx

from . import __version__

CROSSREF = "https://api.crossref.org/works"
EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
STACK_EXCHANGE = "https://api.stackexchange.com/2.3/search/advanced"
BRAVE = "https://api.search.brave.com/res/v1/web/search"
_MAX_BYTES = 1_048_576
_BAD_DATA = "检索服务返回了无法解析的数据，请稍后重试。"


class ResearchError(Exception):
    """Only pass fixed, user-safe messages here. Provider errors may echo keywords."""

    def __init__(self, message: str, status: int = 503, retry_after: int = 0):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class _Throttle:
    """Per-process single flight. Both Stack Exchange sites share one method."""

    def __init__(self):
        self.lock = threading.Lock()
        self.busy = set()
        self.ready = {}
        self.recent = {}

    def start(self, url, params):
        with self.lock:
            now = time.monotonic()
            wait = max(1 if url in self.busy else 0, self.ready.get(url, 0) - now)
            # No query history. Stack Exchange asks clients not to repeat a
            # search within a minute, even when the result set is empty.
            if url == STACK_EXCHANGE:
                self.recent = {k: t for k, t in self.recent.items() if t > now}
                key = hash(tuple(sorted((k, " ".join(str(v).casefold().split())) for k, v in params.items())))
                wait = max(wait, self.recent.get(key, 0) - now)
            if wait > 0:
                seconds = math.ceil(wait)
                raise ResearchError(f"检索间隔过短，请在 {seconds} 秒后重试。", 429, seconds)
            if url == STACK_EXCHANGE:
                self.recent[key] = now + 60
            self.busy.add(url)
            self.ready[url] = now + 1

    def finish(self, url, backoff):
        with self.lock:
            self.busy.discard(url)
            self.ready[url] = max(self.ready[url], time.monotonic() + backoff)


_throttle = _Throttle()


def _delay(value):
    # Reject booleans, fractions, unbounded values and unexpected objects.
    if type(value) not in (int, str):
        return 0
    token = str(value)
    if token.isascii() and token.isdigit() and len(token) <= 8:
        return min(86_400, int(token))
    return 0


async def _read_json(response):
    if response.status_code == 429:
        wait = _delay(response.headers.get("Retry-After")) or 60
        raise ResearchError(f"检索服务暂时限流，请在 {wait} 秒后重试。", 429, wait)
    if response.status_code != 200:
        raise ResearchError("检索服务暂时不可用，请稍后重试或切换来源。", 502)
    raw = bytearray()
    async for chunk in response.aiter_raw():
        if len(chunk) + len(raw) > _MAX_BYTES:
            raise ResearchError(_BAD_DATA, 502)
        raw.extend(chunk)
    coding = response.headers.get("Content-Encoding", "identity").lower()
    if coding in {"gzip", "deflate"}:
        decoder = zlib.decompressobj(31 if coding == "gzip" else 15)
        raw = decoder.decompress(raw, _MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES or not decoder.eof or decoder.unused_data:
            raise ResearchError(_BAD_DATA, 502)
    elif coding != "identity":
        raise ResearchError(_BAD_DATA, 502)
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ResearchError(_BAD_DATA, 502)
    return result


async def get_json(url: str, params: dict, headers: dict | None = None) -> dict:
    if url not in (CROSSREF, EUROPE_PMC, STACK_EXCHANGE, BRAVE):
        raise ResearchError("检索地址不可用。")
    if headers and (url != BRAVE or set(headers) != {"X-Subscription-Token"}):
        raise ResearchError("检索服务配置无效。")
    _throttle.start(url, params)
    backoff = 0
    try:
        # Use a direct transport to avoid HTTPX's INFO-level full-URL logs,
        # ambient proxies, redirects and cookies from other requests.
        request = httpx.Request("GET", url, params=params, headers={
            "User-Agent": f"Fixin/{__version__} (https://github.com/Realkai1221/Fixin)",
            "Accept": "application/json", "Accept-Encoding": "gzip", **(headers or {}),
        }, extensions={"timeout": httpx.Timeout(9, connect=4).as_dict()})
        with anyio.fail_after(12):
            async with httpx.AsyncHTTPTransport(trust_env=False) as transport:
                response = await transport.handle_async_request(request)
                try:
                    data = await _read_json(response)
                finally:
                    await response.aclose()
        if url == STACK_EXCHANGE:
            backoff = _delay(data.get("backoff"))
            if data.get("quota_remaining") == 0:
                backoff = max(backoff, 86_400 - int(time.time()) % 86_400)
        return data
    except ResearchError as exc:
        backoff = exc.retry_after
        raise
    except (httpx.TimeoutException, TimeoutError):
        raise ResearchError("检索超时，请稍后重试或切换来源。", 504) from None
    except (httpx.HTTPError, OSError):
        raise ResearchError("无法连接检索服务，请稍后重试或切换来源。", 502) from None
    except (ValueError, RecursionError, zlib.error):
        raise ResearchError(_BAD_DATA, 502) from None
    finally:
        _throttle.finish(url, backoff)
