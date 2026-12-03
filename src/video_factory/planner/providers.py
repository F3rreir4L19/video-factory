from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import math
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
    ResponseFormatRejected,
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


def canonical_host(base_url: str) -> str:
    """Lowercase host without the root-label dot, so spelling variants compare equal."""
    return (urlsplit(base_url).hostname or "").lower().rstrip(".")


def validate_base_url(base_url: str, allow_remote: bool) -> str:
    try:
        parts = urlsplit(base_url)
    except ValueError:
        raise PlannerError("base URL is malformed") from None
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise PlannerError("base URL must be http(s) with a host")
    if not parts.hostname.isascii():
        # IDNA resolvers map e.g. U+3002 to '.', so non-ASCII hosts could dodge host-based policy
        raise PlannerError("base URL host must be ASCII")
    try:
        parts.port  # noqa: B018 - raises ValueError for a non-numeric/out-of-range port
    except ValueError:
        raise PlannerError("base URL has an invalid port") from None
    if "%" in parts.netloc or any(char <= " " or char == "\\" for char in base_url):
        # urllib percent-decodes the host before connecting, which would dodge host-based policy
        raise PlannerError("base URL must not contain percent-encoding, whitespace or backslashes")
    if ":" not in parts.hostname and not re.fullmatch(r"[A-Za-z0-9._-]+", parts.hostname):
        raise PlannerError("base URL host has unsupported characters")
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


OPENROUTER_HOST = "openrouter.ai"
MAX_CATALOG_BYTES = 4 * 1024 * 1024
_FREE_MODEL = re.compile(r"[A-Za-z0-9._-]{1,60}/[A-Za-z0-9._-]{1,80}:free")
_HTTP_REASONS = {
    400: "bad request",
    401: "authentication failed",
    402: "payment required; not a free request",
    403: "forbidden",
    404: "endpoint or model not found",
    408: "upstream timeout",
    429: "rate limited",
}


def is_openrouter(base_url: str) -> bool:
    host = canonical_host(base_url)
    return host == OPENROUTER_HOST or host.endswith("." + OPENROUTER_HOST)


def enforce_free_only(base_url: str, model: str) -> None:
    """OpenRouter is only authorized for explicit ``:free`` models: no router, no fallback.

    ``openrouter/free`` (a router) and bare ids (paid) are refused; we also send a single
    ``model`` and never a ``models`` fallback list, so a request cannot silently go paid.
    """
    if not is_openrouter(base_url):
        return
    if not _FREE_MODEL.fullmatch(model):
        raise PlannerError("openrouter.ai is authorized only for explicit '<vendor>/<model>:free' models")


def _is_zero_price(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    try:
        return float(value) == 0.0
    except (TypeError, ValueError, OverflowError):
        return False


RESPONSE_FORMATS = ("auto", "json_schema", "json_object", "none")
# Statuses after which "auto" abandons json_schema. OpenRouter does not document which one
# it returns for an unroutable require_parameters request or a refused schema.
_SCHEMA_REFUSAL_CODES = frozenset({400, 404, 422})
_SCHEMA_NAME = "creative_plan_2_0"
_FINISH_REASON = re.compile(r"[A-Za-z_]{1,32}")
_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")


def _unescaped(text: str) -> str:
    """Undo the JSON escapes that can spell printable characters, whether or not it parses."""
    return _UNICODE_ESCAPE.sub(lambda match: chr(int(match[1], 16)), text).replace("\\/", "/")


def _bounded_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 10**12 else None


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
        response_format: str = "auto",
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
        if response_format not in RESPONSE_FORMATS:
            raise PlannerError(f"response format must be one of {', '.join(RESPONSE_FORMATS)}")
        if not json_mode:
            if response_format not in {"auto", "none"}:
                raise PlannerError("--no-json-mode conflicts with a JSON response format")
            response_format = "none"
        self.base_url = validate_base_url(base_url, allow_remote)
        enforce_free_only(self.base_url, model)
        self.model = model
        self.api_key_env = api_key_env
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.temperature = temperature
        self.response_format = response_format
        self._schema_refused = False
        self.last_preflight: dict[str, Any] | None = None

    @property
    def requires_api_key(self) -> bool:
        return not is_loopback_host(urlsplit(self.base_url).hostname or "")

    def describe(self) -> dict[str, Any]:
        parts = urlsplit(self.base_url)
        return {
            "provider": "openai-compatible",
            "endpoint_host": parts.netloc,
            "model": self.model,
            "temperature": self.temperature,
            "max_output_tokens": self.max_output_tokens,
            "response_format": self.response_format,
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

    def _opener(self) -> urllib.request.OpenerDirector:
        handlers: list[Any] = [_NoRedirect()]
        if is_loopback_host(urlsplit(self.base_url).hostname or ""):
            handlers.append(urllib.request.ProxyHandler({}))
        return urllib.request.build_opener(*handlers)

    @staticmethod
    def _read_bounded(response: Any, limit: int, deadline: float) -> bytes:
        chunks: list[bytes] = []
        received = 0
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError
            chunk = response.read1(65536)
            if not chunk:
                return b"".join(chunks)
            received += len(chunk)
            if received > limit:
                raise ProviderError(f"provider response exceeds {limit} bytes")
            chunks.append(chunk)

    def _http_failure(self, error: urllib.error.HTTPError, key: str) -> ProviderError:
        reason = _HTTP_REASONS.get(error.code) or ("upstream server error" if error.code >= 500 else "rejected")
        message = f"provider returned HTTP {error.code} ({reason})"
        retry_after = error.headers.get("Retry-After") if error.headers else None
        if error.code == 429 and retry_after and retry_after.isascii() and retry_after.isdigit() and len(retry_after) <= 6 and int(retry_after) <= 86400:
            message += f"; retry after {int(retry_after)}s"
        return ProviderError(self._redact(message, key))

    def generate(self, request: PlanRequest) -> RawCandidate:
        # stripped: a stray space or newline would also make an echoed key evade detection
        key = os.environ.get(self.api_key_env, "").strip()
        if not key and self.requires_api_key:
            # A keyless remote call can only fail; do not spend a request to learn that.
            raise ProviderError(f"api key environment variable {self.api_key_env} is not set")
        if self.last_preflight is None:
            self.last_preflight = self.preflight()  # openrouter.ai: proves zero price before any POST
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages(request),
            "temperature": self.temperature,
            "max_tokens": self.max_output_tokens,
            "stream": False,
        }
        request_info = self._apply_response_format(payload, request)
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        http_request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        started = time.monotonic()
        deadline = started + self.timeout_seconds
        try:
            with self._opener().open(http_request, timeout=self.timeout_seconds) as response:
                body = self._read_bounded(response, MAX_RESPONSE_BYTES, deadline)
        except ProviderError:
            raise
        except urllib.error.HTTPError as error:
            failure = self._http_failure(error, key)
            if (
                self.response_format == "auto"
                and request_info["response_format"] == "json_schema"
                and error.code in _SCHEMA_REFUSAL_CODES
            ):
                self._schema_refused = True
                raise ResponseFormatRejected(
                    f"{failure}; json_schema structured output refused",
                    request_info,
                ) from None
            raise failure from None
        except (TimeoutError, socket.timeout):
            raise ProviderError(f"provider timed out after {self.timeout_seconds:g}s") from None
        except urllib.error.URLError as error:
            reason = type(error.reason).__name__ if error.reason else "unknown"
            raise ProviderError(f"provider network error ({reason})") from None
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise ProviderError(f"provider I/O error ({type(error).__name__})") from None
        candidate = self._extract(body, latency_seconds=time.monotonic() - started)
        # content and metadata are what gets persisted; error bodies are never stored
        self._refuse_echoed_key(key, candidate.text)
        self._refuse_echoed_key(key, json.dumps(candidate.meta, ensure_ascii=False))
        return RawCandidate(text=candidate.text, meta={**candidate.meta, **request_info})

    def _effective_format(self, schema_available: bool) -> str:
        """The mode of the next request. Only "auto" ever chooses or falls back."""
        if self.response_format != "auto":
            return self.response_format
        report = self.last_preflight or {}
        # Support must be proven by the catalog; hosts without one get plain JSON mode.
        if schema_available and not self._schema_refused and report.get("structured_outputs_supported"):
            return "json_schema"
        return "json_object"

    def _apply_response_format(self, payload: dict[str, Any], request: PlanRequest) -> dict[str, Any]:
        mode = self._effective_format(request.response_schema is not None)
        require_parameters = False
        if mode == "json_schema":
            if request.response_schema is None:
                raise ProviderError("json_schema response format needs a response schema")
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": _SCHEMA_NAME, "strict": True, "schema": request.response_schema},
            }
            if is_openrouter(self.base_url):
                # Route only to endpoints that honour every parameter. This narrows routing;
                # there is still exactly one free model and no fallback model list.
                payload["provider"] = {"require_parameters": True}
                require_parameters = True
        elif mode == "json_object":
            payload["response_format"] = {"type": "json_object"}
        return {"response_format": mode, "require_parameters": require_parameters}

    def preflight(self, *, timeout_seconds: float = 30.0) -> dict[str, Any]:
        """Validate configuration without spending a completion and without the API key.

        For openrouter.ai this reads the public model catalog and proves the model is
        listed with zero price on every axis. Other endpoints only get a key-presence check.
        """
        report: dict[str, Any] = {
            "model": self.model,
            "api_key_env": self.api_key_env,
            "api_key_present": bool(os.environ.get(self.api_key_env, "").strip()),  # never the value
        }
        if not is_openrouter(self.base_url):
            return {**report, "catalog_checked": False}
        request = urllib.request.Request(
            f"{self.base_url}/models", headers={"Accept": "application/json"}, method="GET"
        )  # deliberately no Authorization header
        deadline = time.monotonic() + timeout_seconds
        try:
            with self._opener().open(request, timeout=timeout_seconds) as response:
                body = self._read_bounded(response, MAX_CATALOG_BYTES, deadline)
            entries = json.loads(body.decode("utf-8"))["data"]
            if not isinstance(entries, list):
                raise TypeError
        except ProviderError:
            raise
        except urllib.error.HTTPError as error:
            raise self._http_failure(error, "") from None
        except (TimeoutError, socket.timeout):
            raise ProviderError("model catalog request timed out") from None
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, RecursionError) as error:
            raise ProviderError(f"model catalog unavailable ({type(error).__name__})") from None
        entry = next((item for item in entries if isinstance(item, dict) and item.get("id") == self.model), None)
        if entry is None:
            raise PlannerError("model is not listed in the public OpenRouter catalog")
        pricing = entry.get("pricing")
        if (
            not isinstance(pricing, dict)
            or not {"prompt", "completion"} <= set(pricing)
            or not all(_is_zero_price(v) for v in pricing.values())
        ):
            raise PlannerError("model is not zero-priced in the public OpenRouter catalog")
        supported = entry.get("supported_parameters")
        supported = [item for item in supported if isinstance(item, str)] if isinstance(supported, list) else []
        if self.response_format != "none" and "response_format" not in supported:
            raise PlannerError("model does not advertise response_format support; use --no-json-mode")
        structured = {"response_format", "structured_outputs"} <= set(supported)
        if self.response_format == "json_schema" and not structured:
            raise PlannerError(
                "model does not advertise structured_outputs support; use --response-format auto"
            )
        top = entry.get("top_provider")
        top = top if isinstance(top, dict) else {}
        return {
            **report,
            "catalog_checked": True,
            "zero_priced": True,
            "pricing_fields": sorted(str(name)[:40] for name in pricing)[:20],
            "context_length": _bounded_int(entry.get("context_length")),
            "max_completion_tokens": _bounded_int(top.get("max_completion_tokens")),
            "response_format_supported": "response_format" in supported,
            "structured_outputs_supported": structured,
            "response_format_requested": self.response_format,
            "response_format_planned": (
                self.response_format
                if self.response_format != "auto"
                else ("json_schema" if structured else "json_object")
            ),
        }

    @staticmethod
    def _refuse_echoed_key(key: str, text: str) -> None:
        """A response that reflects the credential is never stored in any artifact.

        Catches verbatim and JSON-escaped echoes. It cannot catch a deliberately re-encoded
        or split key.
        """
        if len(key) >= 8 and (key in text or key in _unescaped(text)):
            raise ProviderError("provider response echoed the api key; discarded")

    @staticmethod
    def _redact(message: str, key: str) -> str:
        return message.replace(key, "[REDACTED]") if key else message

    @staticmethod
    def _extract(body: bytes, *, latency_seconds: float = 0.0) -> RawCandidate:
        try:
            decoded = json.loads(body.decode("utf-8"))
            if not isinstance(decoded, dict):
                raise TypeError
            if "error" in decoded and "choices" not in decoded:
                error = decoded["error"]
                code = error.get("code") if isinstance(error, dict) else None
                raise ProviderError(
                    f"provider reported an error in a 200 response (code={code if isinstance(code, int) else 'n/a'})"
                )
            choice = decoded["choices"][0]
            content = choice["message"]["content"]
        except ProviderError:
            raise
        except (ValueError, KeyError, IndexError, TypeError, RecursionError):
            raise ProviderError("provider response does not match chat/completions shape") from None
        if choice.get("finish_reason") == "error":
            raise ProviderError("provider ended the generation with finish_reason=error")
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("provider returned empty content")
        try:
            content.encode("utf-8")
        except UnicodeEncodeError:
            raise ProviderError("provider content is not valid UTF-8 text") from None
        if choice.get("finish_reason") == "length":
            raise ProviderError("provider output was truncated (finish_reason=length)")
        usage = decoded.get("usage") if isinstance(decoded.get("usage"), dict) else {}
        cost = usage.get("cost")
        has_cost = cost is not None
        if has_cost:
            if (
                isinstance(cost, bool)
                or not isinstance(cost, (int, float))
                or (isinstance(cost, float) and not math.isfinite(cost))
                or cost < 0
            ):
                raise ProviderError("provider reported an invalid cost value")
            if cost > 0:
                raise ProviderError("provider reported a non-zero cost; free-only policy violated")
        response_model = decoded.get("model")
        reason = str(choice.get("finish_reason"))
        meta: dict[str, Any] = {
            "latency_seconds": round(latency_seconds, 3),
            "usage": {
                name: usage[name]
                for name in ("prompt_tokens", "completion_tokens", "total_tokens")
                if isinstance(usage.get(name), int) and not isinstance(usage.get(name), bool)
            },
        }
        if isinstance(response_model, str) and re.fullmatch(r"[A-Za-z0-9._:/@-]{1,100}", response_model):
            meta["response_model"] = response_model
        if has_cost:
            meta["cost"] = cost
        # provider-controlled text: only a plain token is recorded, never a cut-off value
        meta["finish_reason"] = reason if _FINISH_REASON.fullmatch(reason) else "unrecognized"
        return RawCandidate(text=content, meta=meta)
