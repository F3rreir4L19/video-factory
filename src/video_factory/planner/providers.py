from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import time
import os
import re
import socket
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..models import PlannerKind
from .base import (
    MAX_CANDIDATE_BYTES,
    MAX_RESPONSE_BYTES,
    PlannerError,
    PlanRequest,
    ProviderError,
    RawCandidate,
)
from .prompt import correction_prompt

_VERSION_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def read_checked_bytes(path: Path, limit: int, label: str) -> tuple[bytes, str]:
    """Read an operator-supplied file once; return the bytes and their decoded text.

    Callers hash the returned bytes, so the recorded hash is always of the content used.
    """
    try:
        if not path.is_file():
            raise PlannerError(f"{label} is not a regular file")
        with path.open("rb") as handle:
            raw = handle.read(limit + 1)
    except OSError as error:
        raise PlannerError(f"cannot read {label}: {error.strerror or 'I/O error'}") from error
    if len(raw) > limit:
        raise PlannerError(f"{label} exceeds {limit} bytes")
    try:
        text = raw.decode("utf-8")
        text.encode("utf-8")  # rejects lone surrogates that decode could never produce anyway
    except UnicodeError as error:
        raise PlannerError(f"{label} is not valid UTF-8") from error
    if "\x00" in text:
        raise PlannerError(f"{label} contains NUL bytes")
    return raw, text


def read_text_file(path: Path, limit: int, label: str) -> str:
    return read_checked_bytes(path, limit, label)[1]


class ManualImportProvider:
    """Offline flow: imports a candidate produced elsewhere. NOT an LLM integration."""

    planner_kind = PlannerKind.MANUAL_ASSISTED.value
    is_automatic = False
    supports_correction = False

    def __init__(self, candidate: Path):
        # Read exactly once: the hash recorded in describe() is of the text generate() returns.
        raw, self._text = read_checked_bytes(candidate.resolve(), MAX_CANDIDATE_BYTES, "candidate")
        self._sha256 = hashlib.sha256(raw).hexdigest()

    def describe(self) -> dict[str, Any]:
        return {"provider": "manual-import", "candidate_sha256": self._sha256, "network": False}

    def planner_version(self) -> str:
        return "manual-import"

    def generate(self, request: PlanRequest) -> RawCandidate:
        return RawCandidate(text=self._text, meta={"source": "manual-import"})


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def is_loopback_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_base_url(base_url: str, allow_remote: bool) -> str:
    parts = urlsplit(base_url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise PlannerError("base URL must be http(s) with a host")
    try:
        parts.port  # noqa: B018 - raises ValueError for a non-numeric/out-of-range port
    except ValueError:
        raise PlannerError("base URL has an invalid port") from None
    if parts.username or parts.password or parts.query or parts.fragment:
        raise PlannerError("base URL must not contain credentials, query or fragment")
    if not is_loopback_host(parts.hostname):
        if not allow_remote:
            raise PlannerError(
                "remote planner endpoints may incur cost and require --allow-remote"
            )
        if parts.scheme != "https":
            raise PlannerError("remote planner endpoints must use https")
    return base_url.rstrip("/")


class OpenAICompatibleProvider:
    """Optional adapter for any OpenAI-compatible ``/chat/completions`` endpoint.

    Uses only the standard library. The API key is read from an environment variable at
    call time, never stored, logged or written to artifacts. Redirects are refused so a
    credential can never be forwarded to another host.
    """

    planner_kind = PlannerKind.OPENAI_COMPATIBLE.value
    is_automatic = True
    supports_correction = True

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key_env: str = "VF_PLANNER_API_KEY",
        allow_remote: bool = False,
        timeout_seconds: float = 120.0,
        max_output_tokens: int = 8192,
        temperature: float = 0.7,
        json_mode: bool = True,
    ):
        if not re.fullmatch(r"[A-Za-z0-9._:/@-]{1,100}", model):
            raise PlannerError("model id has unsupported characters")
        if not re.fullmatch(r"[A-Z_][A-Z0-9_]{0,63}", api_key_env):
            raise PlannerError("api key env var name must look like VF_PLANNER_API_KEY")
        if not 1 <= timeout_seconds <= 600:
            raise PlannerError("timeout must be between 1 and 600 seconds")
        if not 256 <= max_output_tokens <= 32768:
            raise PlannerError("max output tokens must be between 256 and 32768")
        if not 0 <= temperature <= 2:
            raise PlannerError("temperature must be between 0 and 2")
        self.base_url = validate_base_url(base_url, allow_remote)
        self.model = model
        self.api_key_env = api_key_env
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.temperature = temperature
        self.json_mode = json_mode

    def describe(self) -> dict[str, Any]:
        parts = urlsplit(self.base_url)
        return {
            "provider": "openai-compatible",
            "endpoint_host": parts.netloc,
            "model": self.model,
            "temperature": self.temperature,
            "max_output_tokens": self.max_output_tokens,
            "json_mode": self.json_mode,
            "network": True,
            "loopback": is_loopback_host(parts.hostname or ""),
        }

    def planner_version(self) -> str:
        return _VERSION_SAFE.sub("-", self.model)[:40] or "unknown"

    def _messages(self, request: PlanRequest) -> list[dict[str, str]]:
        messages = [
            {"role": "system", "content": request.system_prompt},
            {"role": "user", "content": request.user_prompt},
        ]
        if request.correction is not None:
            messages.append({"role": "assistant", "content": request.correction.previous_text})
            messages.append({"role": "user", "content": correction_prompt(request.correction.errors)})
        return messages

    def generate(self, request: PlanRequest) -> RawCandidate:
        key = os.environ.get(self.api_key_env, "")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages(request),
            "temperature": self.temperature,
            "max_tokens": self.max_output_tokens,
            "stream": False,
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        http_request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        handlers: list[Any] = [_NoRedirect()]
        if is_loopback_host(urlsplit(self.base_url).hostname or ""):
            handlers.append(urllib.request.ProxyHandler({}))
        opener = urllib.request.build_opener(*handlers)
        deadline = time.monotonic() + self.timeout_seconds
        try:
            with opener.open(http_request, timeout=self.timeout_seconds) as response:
                chunks: list[bytes] = []
                received = 0
                while True:
                    if time.monotonic() > deadline:
                        raise TimeoutError
                    chunk = response.read1(65536)
                    if not chunk:
                        break
                    received += len(chunk)
                    if received > MAX_RESPONSE_BYTES:
                        raise ProviderError(f"provider response exceeds {MAX_RESPONSE_BYTES} bytes")
                    chunks.append(chunk)
                body = b"".join(chunks)
        except ProviderError:
            raise
        except urllib.error.HTTPError as error:
            raise ProviderError(self._redact(f"provider returned HTTP {error.code}", key)) from None
        except (TimeoutError, socket.timeout):
            raise ProviderError(f"provider timed out after {self.timeout_seconds:g}s") from None
        except urllib.error.URLError as error:
            reason = type(error.reason).__name__ if error.reason else "unknown"
            raise ProviderError(f"provider network error ({reason})") from None
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise ProviderError(f"provider I/O error ({type(error).__name__})") from None
        return self._extract(body)

    @staticmethod
    def _redact(message: str, key: str) -> str:
        return message.replace(key, "[REDACTED]") if key else message

    @staticmethod
    def _extract(body: bytes) -> RawCandidate:
        try:
            decoded = json.loads(body.decode("utf-8"))
            choice = decoded["choices"][0]
            content = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError, RecursionError):
            raise ProviderError("provider response does not match chat/completions shape") from None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("provider returned empty content")
        try:
            content.encode("utf-8")
        except UnicodeEncodeError:
            raise ProviderError("provider content is not valid UTF-8 text") from None
        if choice.get("finish_reason") == "length":
            raise ProviderError("provider output was truncated (finish_reason=length)")
        usage = decoded.get("usage") if isinstance(decoded.get("usage"), dict) else {}
        meta = {
            "finish_reason": str(choice.get("finish_reason"))[:32],
            "usage": {
                name: usage[name]
                for name in ("prompt_tokens", "completion_tokens", "total_tokens")
                if isinstance(usage.get(name), int)
            },
        }
        return RawCandidate(text=content, meta=meta)
