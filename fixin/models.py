"""Synchronous, explicitly configured text generation for Fixin."""

import os
import subprocess
import threading
import time

import httpx


class ModelUnavailable(Exception):
    """The caller can fall back to retrieval without revealing request details."""


_LOCAL = "http://127.0.0.1:8795/v1"
_OPENAI = "https://api.openai.com/v1/responses"
_TIMEOUT = httpx.Timeout(45, connect=3)
_MAX_TOKENS = 512
_probe_lock = threading.Lock()
_probe_key = None
_probed_model = ""
_next_probe = 0.0


def _probe(provider: str, setting: str) -> str:
    if provider == "apple":
        if not os.path.isabs(setting):
            return ""
        subprocess.run(
            [setting, "--check"], check=True, timeout=5,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return "Apple Foundation Models"
    response = httpx.get(f"{_LOCAL}/models", timeout=1, trust_env=False)
    response.raise_for_status()
    models = response.json()["data"]
    return setting or next((
        row["id"] for row in models
        if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"]
    ), "")


def _settings() -> tuple[str, str]:
    global _probe_key, _probed_model, _next_probe
    apple = os.getenv("FIXIN_APPLE_BIN", "").strip()
    provider = os.getenv("FIXIN_PROVIDER", "apple" if apple else "local").strip().lower()
    if provider == "openai":
        return provider, os.getenv("OPENAI_MODEL", "").strip()
    if provider not in ("apple", "local"):
        return "off", ""
    setting = apple if provider == "apple" else os.getenv("FIXIN_LOCAL_MODEL", "").strip()
    with _probe_lock:
        if (provider, setting) != _probe_key or time.monotonic() >= _next_probe:
            try:
                _probed_model = _probe(provider, setting)
            except (httpx.HTTPError, OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
                _probed_model = ""
            _probe_key = (provider, setting)
            _next_probe = time.monotonic() + 10
        return provider, _probed_model


def info() -> dict:
    provider, model = _settings()
    external = provider == "openai"
    # Never probe a paid endpoint. OpenAI availability means configured.
    available = bool(model) and (not external or bool(os.getenv("OPENAI_API_KEY", "").strip()))
    return {
        "available": available,
        "provider": provider,
        "model": os.path.basename(model) if os.path.isabs(model) else model,
        "external": external,
    }


def _openai_text(model: str, prompt: str, system: str) -> str:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise ModelUnavailable("未配置模型服务密钥。")
    response = httpx.post(
        _OPENAI,
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": model, "input": prompt, "instructions": system,
            "store": False, "max_output_tokens": _MAX_TOKENS,
        },
        timeout=_TIMEOUT,
        trust_env=False,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("status") != "completed":
        raise ModelUnavailable("模型未能生成完整回答。")
    return "".join(
        part["text"] for item in body["output"] if item.get("type") == "message"
        for part in item["content"] if part.get("type") == "output_text"
    )


def _local_text(model: str, prompt: str, system: str) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response = httpx.post(
        f"{_LOCAL}/chat/completions",
        json={
            "model": model, "messages": messages, "max_tokens": _MAX_TOKENS,
            "temperature": 0.0, "stream": False,
        },
        timeout=_TIMEOUT,
        trust_env=False,
    )
    response.raise_for_status()
    choice = response.json()["choices"][0]
    if choice.get("finish_reason") not in ("stop", None):
        raise ModelUnavailable("本地模型未能生成完整回答。")
    return choice["message"]["content"]


def respond(prompt: str, system: str = "") -> str:
    provider, model = _settings()
    if not model:
        raise ModelUnavailable("模型暂时不可用。")
    try:
        if provider == "apple":
            text = subprocess.run(
                [os.environ["FIXIN_APPLE_BIN"].strip()], check=True, timeout=30,
                input=f"{system}\n\n{prompt}", encoding="utf-8",
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            ).stdout.strip()
        else:
            generate = _openai_text if provider == "openai" else _local_text
            text = generate(model, prompt, system).strip()
    except (httpx.HTTPError, OSError, subprocess.SubprocessError, ValueError,
            TypeError, KeyError, IndexError, AttributeError):
        raise ModelUnavailable("模型请求失败或响应格式异常。") from None
    if not text:
        raise ModelUnavailable("模型没有返回可用文本。")
    return text
