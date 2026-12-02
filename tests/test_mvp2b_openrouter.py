"""MVP2-B-R1: OpenRouter free-only policy and hardened failure handling.

The opener/stub doubles here are *mocks*: they prove the guards (free-only, key handling,
error classification, cost check, no retry). Real OpenRouter evidence lives in
docs/mvp2b/r1/ and is only claimed there.
"""

import io
import json
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from video_factory import cli
from video_factory.pipeline_mvp2b import PlanGenerationError, plan_mvp2b
from video_factory.planner.base import PlannerError, PlanRequest, ProviderError
from video_factory.planner.providers import OpenAICompatibleProvider, enforce_free_only
from test_mvp2b_planner import (  # noqa: F401  (fixtures + stub helpers are shared)
    SECRET,
    adapter,
    base_plan,
    briefing,
    completion,
    dumps,
    reply,
    root,
    stub_factory,
)

OPENROUTER = "https://openrouter.ai/api/v1"
FREE_MODEL = "vendor/model:free"
KEY_ENV = "OPENROUTER_API_KEY"


# --- free-only policy ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "model",
    [
        "openai/gpt-4o",  # paid
        "openrouter/free",  # router: may pick any endpoint
        "vendor/model",  # bare id
        "vendor/model:free:nitro",  # routing suffix after :free
        "vendor/model:nitro",
        "vendor/model:floor",
        "model:free",  # no vendor segment
        "vendor/model:FREE",
        "vendor/model:free ",
        "../vendor/model:free",
        "a/b/c:free",
    ],
)
def test_openrouter_refuses_anything_but_an_explicit_free_model(model: str) -> None:
    with pytest.raises(PlannerError, match="authorized only for explicit"):
        enforce_free_only(OPENROUTER, model)
    with pytest.raises(PlannerError):
        OpenAICompatibleProvider(base_url=OPENROUTER, model=model, allow_remote=True)


def test_free_policy_accepts_explicit_free_and_leaves_other_hosts_alone() -> None:
    enforce_free_only(OPENROUTER, "google/gemma-4-31b-it:free")
    enforce_free_only("https://OpenRouter.AI/api/v1", "vendor/model:free")
    for host in ("http://127.0.0.1:1/v1", "https://api.example.com/v1"):
        enforce_free_only(host, "any/paid-model")  # policy only governs openrouter.ai


@pytest.mark.parametrize(
    "url",
    [
        "https://OPENROUTER.ai/api/v1",
        "https://openrouter.ai./api/v1",  # root-label dot still resolves to OpenRouter
        "https://OpenRouter.AI../api/v1",
        "https://api.openrouter.ai/v1",  # subdomains are governed too
    ],
)
def test_policy_cannot_be_dodged_by_host_spelling(url: str) -> None:
    with pytest.raises(PlannerError, match="authorized only for explicit"):
        OpenAICompatibleProvider(base_url=url, model="openai/gpt-4o", allow_remote=True)


@pytest.mark.parametrize("url", ["https://openrouter。ai/api/v1", "https://ｏpenrouter.ai/api/v1", "https://openrouter.ai\u3002/v1"])
def test_non_ascii_hosts_are_refused_because_idna_can_map_them_to_openrouter(url: str) -> None:
    with pytest.raises(PlannerError, match="ASCII"):
        OpenAICompatibleProvider(base_url=url, model="openai/gpt-4o", allow_remote=True)


def test_policy_cannot_be_dodged_with_lookalike_hosts() -> None:
    # lookalike hosts are different hosts: they still need --allow-remote and are not "authorized"
    with pytest.raises(PlannerError, match="--allow-remote"):
        OpenAICompatibleProvider(base_url="https://openrouter.ai.evil.example/v1", model="m")


# --- doubles for the HTTP layer -----------------------------------------------------------

class FakeResponse:
    def __init__(self, body: bytes):
        self._buffer = io.BytesIO(body)

    def read1(self, size: int) -> bytes:
        return self._buffer.read(size)

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class FakeOpener:
    def __init__(self, routes: dict[tuple[str, str], bytes | Exception]):
        self.routes = routes
        self.calls: list[dict[str, Any]] = []

    def open(self, request: Any, timeout: float | None = None) -> FakeResponse:
        self.calls.append(
            {
                "method": request.get_method(),
                "url": request.full_url,
                "auth": request.get_header("Authorization"),
                "body": json.loads(request.data) if request.data else None,
            }
        )
        outcome = self.routes[(request.get_method(), request.full_url)]
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)


def catalog(**changes: Any) -> bytes:
    entry: dict[str, Any] = {
        "id": FREE_MODEL,
        "pricing": {"prompt": "0", "completion": "0"},
        "supported_parameters": ["response_format", "temperature"],
        "context_length": 262144,
        "top_provider": {"max_completion_tokens": 32768},
    }
    entry.update(changes)
    return json.dumps({"data": [{"id": "other/x", "pricing": {"prompt": "1"}}, entry]}).encode()


def openrouter_provider(opener: FakeOpener, monkeypatch: pytest.MonkeyPatch, **options: Any) -> OpenAICompatibleProvider:
    provider = OpenAICompatibleProvider(
        base_url=OPENROUTER, model=FREE_MODEL, allow_remote=True, api_key_env=KEY_ENV, **options
    )
    monkeypatch.setattr(provider, "_opener", lambda: opener)
    return provider


def routes(chat: bytes | Exception, listing: bytes | Exception | None = None) -> dict[tuple[str, str], bytes | Exception]:
    return {("GET", f"{OPENROUTER}/models"): catalog() if listing is None else listing,
            ("POST", f"{OPENROUTER}/chat/completions"): chat}


# --- preflight ----------------------------------------------------------------------------

def test_preflight_proves_zero_price_without_sending_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(routes(b""))
    report = openrouter_provider(opener, monkeypatch).preflight()
    assert report["zero_priced"] is True and report["response_format_supported"] is True
    assert report["api_key_present"] is True and SECRET not in json.dumps(report)
    assert [(c["method"], c["auth"]) for c in opener.calls] == [("GET", None)]


@pytest.mark.parametrize(
    ("listing", "message"),
    [
        (catalog(pricing={"prompt": "0", "completion": "0.0000005"}), "not zero-priced"),
        (catalog(pricing={"prompt": "0", "completion": "0", "request": "0.01"}), "not zero-priced"),
        (catalog(pricing={}), "not zero-priced"),
        (catalog(pricing={"prompt": "free", "completion": "0"}), "not zero-priced"),
        (catalog(id="vendor/other:free"), "not listed"),
        (catalog(supported_parameters=["temperature"]), "response_format"),
        (b"<html>not json</html>", "unavailable"),
        (json.dumps({"data": "nope"}).encode(), "unavailable"),
        (json.dumps({"data": None}).encode(), "unavailable"),
        (catalog(pricing={"prompt": False, "completion": False}), "not zero-priced"),
        (catalog(pricing={"prompt": "0"}), "not zero-priced"),
        (catalog(supported_parameters="response_format"), "response_format"),
        (catalog(supported_parameters=5), "response_format"),
    ],
)
def test_preflight_refuses_unproven_models(monkeypatch: pytest.MonkeyPatch, listing: bytes, message: str) -> None:
    provider = openrouter_provider(FakeOpener(routes(b"", listing)), monkeypatch)
    with pytest.raises((PlannerError, ProviderError), match=message):
        provider.preflight()


def test_preflight_json_mode_off_does_not_need_response_format(monkeypatch: pytest.MonkeyPatch) -> None:
    listing = catalog(supported_parameters=["temperature"])
    provider = openrouter_provider(FakeOpener(routes(b"", listing)), monkeypatch, json_mode=False)
    assert provider.preflight()["zero_priced"] is True


def test_catalog_failures_are_clean_provider_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    for failure, message in [
        (urllib.error.HTTPError(f"{OPENROUTER}/models", 503, "x", Message(), None), "HTTP 503"),
        (TimeoutError(), "timed out"),
        (OSError("boom"), "unavailable"),
    ]:
        provider = openrouter_provider(FakeOpener(routes(b"", failure)), monkeypatch)
        with pytest.raises(ProviderError, match=message):
            provider.preflight()


# --- generation through the openrouter code path ------------------------------------------

def chat_body(**usage: Any) -> bytes:
    payload = completion(dumps(base_plan()))
    payload["model"] = FREE_MODEL
    payload["usage"] = {"prompt_tokens": 1200, "completion_tokens": 6000, "total_tokens": 7200, **usage}
    return json.dumps(payload).encode()


def test_openrouter_run_verifies_catalog_before_posting_and_records_metrics(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(routes(chat_body(cost=0)))
    provider = openrouter_provider(opener, monkeypatch)
    result = plan_mvp2b(root, briefing, provider, max_corrections=0)

    assert [c["method"] for c in opener.calls] == ["GET", "POST"]
    assert opener.calls[0]["auth"] is None and opener.calls[1]["auth"] == f"Bearer {SECRET}"
    sent = opener.calls[1]["body"]
    assert sent["model"] == FREE_MODEL and "models" not in sent and "provider" not in sent
    manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
    meta = manifest["attempts"][0]["provider_meta"]
    assert meta["usage"] == {"prompt_tokens": 1200, "completion_tokens": 6000, "total_tokens": 7200}
    assert meta["response_model"] == FREE_MODEL and meta["cost"] == 0
    assert isinstance(meta["latency_seconds"], float) and meta["latency_seconds"] >= 0
    assert all(SECRET not in p.read_text(encoding="utf-8", errors="ignore")
               for p in (root / "build").rglob("*") if p.is_file())


def test_paid_listing_blocks_the_post_entirely(root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    paid = catalog(pricing={"prompt": "0.000001", "completion": "0.000002"})
    opener = FakeOpener(routes(chat_body(), paid))
    with pytest.raises(PlanGenerationError, match="not zero-priced"):
        plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    assert [c["method"] for c in opener.calls] == ["GET"], "no completion may be requested"


def test_non_zero_cost_in_response_is_a_policy_failure(root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(routes(chat_body(cost=0.0042)))
    with pytest.raises(PlanGenerationError, match="free-only policy violated"):
        plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))


def test_remote_without_key_fails_before_any_network(root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(KEY_ENV, raising=False)
    opener = FakeOpener(routes(chat_body()))
    with pytest.raises(PlanGenerationError, match=f"{KEY_ENV} is not set"):
        plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    assert opener.calls == []


def test_loopback_without_key_is_still_allowed(root: Path, briefing: Path, stub_factory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VF_PLANNER_API_KEY", raising=False)
    stub = stub_factory(lambda h, body, n: reply(h, completion(dumps(base_plan()))))
    assert plan_mvp2b(root, briefing, adapter(stub))["provider_calls"] == 1
    assert stub.seen[0]["auth"] is None


# --- classified failures: auth, payment, rate limit, upstream -----------------------------

@pytest.mark.parametrize(
    ("status", "headers", "expected"),
    [
        (401, {}, "HTTP 401 (authentication failed)"),
        (402, {}, "HTTP 402 (payment required; not a free request)"),
        (403, {}, "HTTP 403 (forbidden)"),
        (404, {}, "HTTP 404 (endpoint or model not found)"),
        (429, {"Retry-After": "17"}, "HTTP 429 (rate limited); retry after 17s"),
        (429, {"Retry-After": "soon"}, "HTTP 429 (rate limited)"),
        (429, {"Retry-After": "-5"}, "HTTP 429 (rate limited)"),
        (429, {"Retry-After": "9" * 5000}, "HTTP 429 (rate limited)"),
        (429, {"Retry-After": "\u00b2"}, "HTTP 429 (rate limited)"),
        (503, {}, "HTTP 503 (upstream server error)"),
    ],
)
def test_http_failures_are_classified_not_retried_and_leave_diagnostics(
    root: Path, briefing: Path, stub_factory, monkeypatch: pytest.MonkeyPatch, status: int, headers: dict, expected: str
) -> None:
    monkeypatch.setenv("VF_PLANNER_API_KEY", SECRET)
    stub = stub_factory(lambda h, b, n: reply(h, {"error": {"message": f"echo {SECRET}"}}, status=status, headers=headers))
    with pytest.raises(PlanGenerationError) as failure:
        plan_mvp2b(root, briefing, adapter(stub))
    message = str(failure.value)
    assert expected in message and SECRET not in message and "echo" not in message
    assert len(stub.seen) == 1, "rate limits and auth errors must not be retried or amplified"
    manifest = json.loads(failure.value.manifest_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
    assert manifest["status"] == "FAILED" and manifest["attempts"][0]["outcome"] == "PROVIDER_ERROR"
    assert not (failure.value.manifest_path.parent / "plan.validated.json").exists()  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"error": {"code": 502, "message": f"upstream {SECRET}"}}, r"error in a 200 response \(code=502\)"),
        ({"error": "plain string"}, r"code=n/a"),
        ({"choices": [{"message": {"content": "{}"}}], "usage": {"cost": "0.5"}}, "invalid cost"),
        ({"choices": [{"message": {"content": "{}"}}], "usage": {"cost": -1}}, "invalid cost"),
        ({"choices": [{"message": {"content": "{}"}}], "usage": {"cost": True}}, "invalid cost"),
        ({"choices": [{"message": {"content": "{}"}, "finish_reason": "error"}]}, "finish_reason=error"),
        ({"choices": [{"message": {"content": "{}"}, "finish_reason": "length"}]}, "truncated"),
        ({"choices": [{"message": {"content": None}}]}, "empty content"),
        ({"choices": []}, "does not match"),
        ([1, 2, 3], "does not match"),
        ("a string", "does not match"),
    ],
)
def test_in_body_errors_and_truncation_fail_closed(
    root: Path, briefing: Path, stub_factory, monkeypatch: pytest.MonkeyPatch, body: Any, message: str
) -> None:
    monkeypatch.setenv("VF_PLANNER_API_KEY", SECRET)
    stub = stub_factory(lambda h, b, n: reply(h, body))
    with pytest.raises(PlanGenerationError, match=message) as failure:
        plan_mvp2b(root, briefing, adapter(stub))
    assert SECRET not in str(failure.value) and len(stub.seen) == 1


def test_truncated_output_is_never_validated_even_if_it_parses(root: Path, briefing: Path, stub_factory) -> None:
    stub = stub_factory(lambda h, b, n: reply(h, completion(dumps(base_plan()), finish="length")))
    with pytest.raises(PlanGenerationError, match="truncated"):
        plan_mvp2b(root, briefing, adapter(stub))
    assert len(stub.seen) == 1


def test_invalid_json_content_gets_at_most_two_corrections(root: Path, briefing: Path, stub_factory) -> None:
    stub = stub_factory(lambda h, b, n: reply(h, completion("this is not json")))
    with pytest.raises(PlanGenerationError, match="candidate rejected"):
        plan_mvp2b(root, briefing, adapter(stub))
    assert len(stub.seen) == 3


# --- CLI ----------------------------------------------------------------------------------

def test_nan_cost_is_rejected_and_never_reaches_the_manifest(root: Path, briefing: Path, stub_factory) -> None:
    raw = b'{"choices":[{"message":{"content":"{}"}}],"usage":{"cost":NaN}}'
    stub = stub_factory(lambda h, b, n: reply(h, raw))
    with pytest.raises(PlanGenerationError, match="invalid cost") as failure:
        plan_mvp2b(root, briefing, adapter(stub))
    assert "NaN" not in failure.value.manifest_path.read_text(encoding="utf-8")  # type: ignore[union-attr]


def test_usage_booleans_are_not_token_counts(root: Path, briefing: Path, stub_factory) -> None:
    body = completion(dumps(base_plan()))
    body["usage"] = {"prompt_tokens": True, "completion_tokens": 5, "total_tokens": 5}
    stub = stub_factory(lambda h, b, n: reply(h, body))
    result = plan_mvp2b(root, briefing, adapter(stub))
    meta = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))["attempts"][0]["provider_meta"]
    assert meta["usage"] == {"completion_tokens": 5, "total_tokens": 5}


def test_preflight_result_is_reused_not_repeated(root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(routes(chat_body(cost=0)))
    provider = openrouter_provider(opener, monkeypatch)
    provider.generate(PlanRequest("s", "u"))
    provider.generate(PlanRequest("s", "u"))
    assert [c["method"] for c in opener.calls] == ["GET", "POST", "POST"]


def test_cli_check_planner_not_ready_branch_without_key(
    capsys: pytest.CaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(KEY_ENV, raising=False)
    opener = FakeOpener(routes(b""))
    monkeypatch.setattr(OpenAICompatibleProvider, "_opener", lambda self: opener)
    code = cli.main(["check-planner", "--base-url", OPENROUTER, "--allow-remote", "--api-key-env", KEY_ENV, "--model", FREE_MODEL])
    captured = capsys.readouterr()
    report = json.loads(captured.err)
    assert code == 1 and captured.out == ""
    assert report["status"] == "NOT_READY" and report["zero_priced"] is True and report["api_key_present"] is False


def test_cli_check_planner_is_not_ready_without_key_and_refuses_paid_models(
    capsys: pytest.CaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(KEY_ENV, raising=False)
    common = ["check-planner", "--base-url", OPENROUTER, "--allow-remote", "--api-key-env", KEY_ENV]
    code = cli.main([*common, "--model", "openai/gpt-4o"])
    captured = capsys.readouterr()
    assert code == 1 and "authorized only for explicit" in captured.err and captured.out == ""


def test_cli_check_planner_loopback_needs_no_key(capsys: pytest.CaptureFixture) -> None:
    assert cli.main(["check-planner", "--base-url", "http://127.0.0.1:9/v1", "--model", "m"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "PASS"
