"""MVP2-B-R2: structural reliability of CreativePlan generation (offline).

The three candidates under docs/mvp2b/r1/real-run-nemotron are REAL provider output and are
read only. Everything else here (FakeProvider, FakeOpener, modified fixtures) is a mock:
it proves the boundary logic, not that any real model now produces a valid plan.
"""

import copy
import hashlib
import json
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from video_factory import cli
from video_factory.hashing import stable_hash
from video_factory.models import CreativePlan
from video_factory.pipeline_mvp2b import PlanGenerationError, plan_mvp2b, validate_mvp2b
from video_factory.planner.base import MAX_HINT_CHARS, MAX_REPORTED_ERRORS, PlannerError, PlanRequest
from video_factory.planner.feedback import cross_field_findings, diagnose
from video_factory.planner.prompt import build_prompt, correction_prompt
from video_factory.planner.providers import OpenAICompatibleProvider
from video_factory.planner.structure import (
    PLACEHOLDER_OPEN,
    contract_schema,
    plan_skeleton,
    provider_schema,
)
from video_factory.planner.validation import (
    CandidateFormatError,
    parse_candidate,
    stamp_provenance,
    validate_plan_data,
)
from test_mvp2b_openrouter import (  # noqa: F401
    KEY_ENV,
    OPENROUTER,
    FakeOpener,
    catalog,
    chat_body,
    openrouter_provider,
    routes,
)
from test_mvp2b_planner import (  # noqa: F401
    SECRET,
    FakeProvider,
    base_plan,
    briefing,
    dumps,
    root,
)

SOURCE = Path(__file__).resolve().parents[1]
ORIGINALS = SOURCE / "docs" / "mvp2b" / "r1" / "real-run-nemotron"
RECORDED = json.loads((ORIGINALS / "run" / "manifest.json").read_text(encoding="utf-8"))
STRUCTURED = ["response_format", "structured_outputs", "temperature", "max_tokens"]
POST = ("POST", f"{OPENROUTER}/chat/completions")


def real_text(number: int) -> str:
    return (ORIGINALS / "run" / "attempts" / f"attempt-{number:02d}.raw.txt").read_bytes().decode("utf-8")


def real_stamped(number: int) -> dict:
    data = parse_candidate(real_text(number)).data
    stamp_provenance(
        data,
        briefing_sha256=RECORDED["briefing"]["sha256"],
        prompt_version="mvp2b-creative-plan-v1",
        created_date="2026-12-03",
        automatic_planner=("openai_compatible", "replay"),
    )
    return data


def rejection(data: dict) -> ValidationError:
    with pytest.raises(ValidationError) as caught:
        CreativePlan.model_validate(data)
    return caught.value


def by_loc(items: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    return {item["loc"]: item for item in items}


# --- the preserved real evidence ------------------------------------------------------------

def test_original_evidence_is_byte_identical_to_its_checksums() -> None:
    lines = (ORIGINALS / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 8
    for line in lines:
        digest, name = line.split(maxsplit=1)
        assert hashlib.sha256((ORIGINALS / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.parametrize("number", [1, 2, 3])
def test_real_candidates_reproduce_the_recorded_errors_and_stay_rejected(number: int) -> None:
    recorded = RECORDED["attempts"][number - 1]
    assert hashlib.sha256(real_text(number).encode("utf-8")).hexdigest() == recorded["raw_sha256"]
    error = rejection(real_stamped(number))
    first = [
        {"loc": ".".join(map(str, e["loc"])) or "$", "msg": e["msg"]} for e in error.errors()
    ][:20]
    assert first == recorded["errors"]


def test_attempt_one_feedback_no_longer_hides_errors_behind_repeated_scene_errors() -> None:
    data = real_stamped(1)
    assert len(rejection(data).errors()) == 63  # 43 of them never reached the model
    items = diagnose(data, rejection(data))
    found = by_loc(items)
    assert len(items) <= MAX_REPORTED_ERRORS and not any("omitted" in i["msg"] for i in items)
    for loc in ("metadata", "full_script", "planner", "scenes.*.motion", "scenes.*.motions", "video.timing"):
        assert loc in found, loc
    assert "12 ocorrências" in found["scenes.*.motion"]["hint"]
    assert "project.full_script" in found["full_script"]["hint"]
    assert "video.narration_direction.profile" in found["voice.profile"]["hint"]


def test_attempt_three_feedback_reports_the_masked_timing_invariant_with_the_missing_fields() -> None:
    data = real_stamped(3)
    items = diagnose(data, rejection(data))
    assert [i["loc"] for i in items] == [
        "scenes.*.duration_seconds",
        "video.background",
        "video.narration_direction",
        "video.default_transition",
    ]
    assert "duration_seconds=null" in items[0]["hint"] and "0,1,2" in items[0]["hint"]
    assert '"profile"' in items[2]["hint"] and '"easing"' in items[3]["hint"]
    rendered = correction_prompt(items)
    assert "duration_seconds is only accepted in manual timing mode" in rendered


def test_hand_modified_probe_shows_the_masking_and_is_not_a_validated_llm_plan(root: Path) -> None:
    """Diagnostic only: this input is edited by hand, so it proves nothing about the model."""
    probe = real_stamped(3)
    for key in ("background", "narration_direction", "default_transition"):
        probe["video"][key] = base_plan()["video"][key]
    assert [e["msg"] for e in rejection(probe).errors()] == [
        "Value error, duration_seconds is only accepted in manual timing mode"
    ]
    assert [i["loc"] for i in diagnose(probe, rejection(probe))] == ["scenes.*.duration_seconds"]


def test_replaying_the_real_run_through_the_pipeline_still_fails_with_better_feedback(
    root: Path, briefing: Path
) -> None:
    provider = FakeProvider([real_text(1), real_text(2), real_text(3)])
    with pytest.raises(PlanGenerationError, match="candidate rejected") as caught:
        plan_mvp2b(root, briefing, provider)
    out = caught.value.manifest_path.parent
    manifest = json.loads(caught.value.manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "FAILED" and manifest["approval"] == "NOT_DONE"
    assert [a["outcome"] for a in manifest["attempts"]] == ["INVALID"] * 3
    assert not (out / "plan.validated.json").exists()
    assert not (root / "approvals").exists()
    for number in (1, 2, 3):
        assert (out / "attempts" / f"attempt-{number:02d}.raw.txt").read_bytes() == real_text(number).encode()
        attempt = manifest["attempts"][number - 1]
        assert attempt["normalizations"] == []
        assert "metadata.planner_version" in {c["field"] for c in attempt["provenance_stamped"]} or number < 3
    assert any(i["loc"] == "metadata" for i in provider.requests[1].correction.errors)
    assert all(r.response_schema == provider_schema() for r in provider.requests)
    assert (out / "attempts" / "prompt.json").is_file()


# --- invariants: one implementation, shared by validation and diagnostics --------------------

def _break_ids(plan: dict) -> None:
    plan["scenes"][1]["scene_id"] = "scene-09"


def _break_roles(plan: dict) -> None:
    for scene in plan["scenes"]:
        if scene["narrative_role"] == "twist":
            scene["narrative_role"] = "clue"


def _break_script(plan: dict) -> None:
    plan["project"]["full_script"] += " fim."


def _break_automatic(plan: dict) -> None:
    plan["video"]["timing"]["mode"] = "automatic"
    plan["scenes"][2]["duration_seconds"] = 9.0


def _break_manual(plan: dict) -> None:
    plan["video"]["timing"]["mode"] = "manual"


def _break_emphasis(plan: dict) -> None:
    plan["video"]["narration_direction"]["emphases"] = [
        {"start_word_index": 0, "end_word_index": 999, "level": "mild"}
    ]


def _break_overlap(plan: dict) -> None:
    plan["scenes"][0]["narration_direction"] = {
        "profile": "suspense",
        "emphases": [
            {"start_word_index": 0, "end_word_index": 3, "level": "mild"},
            {"start_word_index": 2, "end_word_index": 4, "level": "strong"},
        ],
    }


@pytest.mark.parametrize(
    "mutate",
    [_break_ids, _break_roles, _break_script, _break_automatic, _break_manual, _break_emphasis, _break_overlap],
)
def test_every_cross_invariant_is_rejected_by_the_model_and_explained_by_diagnostics(mutate: Any) -> None:
    plan = base_plan()
    mutate(plan)
    error = rejection(plan)
    messages = [item.message for item in cross_field_findings(plan)]
    assert messages and error.errors()[0]["msg"] == f"Value error, {messages[0]}"
    items = diagnose(plan, error)
    assert len(items) >= 1 and all(i["loc"] != "$" for i in items), "root error must be deduplicated"


def test_all_cross_invariants_are_reported_together_even_when_structure_is_broken() -> None:
    plan = base_plan()
    for mutate in (_break_ids, _break_roles, _break_script, _break_automatic, _break_emphasis):
        mutate(plan)
    del plan["video"]["background"]
    locs = [i["loc"] for i in diagnose(plan, rejection(plan))]
    for expected in ("scenes.*.scene_id", "scenes.*.narrative_role", "project.full_script",
                     "scenes.*.duration_seconds", "video.background"):
        assert expected in locs
    assert any("emphases" in loc for loc in locs)


def test_valid_fixture_has_no_cross_findings() -> None:
    assert cross_field_findings(base_plan()) == []


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"scenes": "x"},
        {"scenes": [1, 2]},
        {"scenes": [{}], "video": [], "project": 5},
        {"scenes": [{"scene_id": 1, "narrative_role": [], "narration": 2, "duration_seconds": {}}],
         "video": {"timing": {"mode": []}, "narration_direction": {"emphases": [1, {"start_word_index": "a"}]}}},
        {"scenes": [{"narration": "a b", "narration_direction": "x"}], "video": {"narration_direction": {"emphases": 3}}},
    ],
)
def test_diagnostics_never_crash_on_hostile_shapes(data: dict) -> None:
    diagnose(data, rejection(data))


def test_feedback_is_bounded_and_never_echoes_candidate_values() -> None:
    plan = base_plan()
    plan["video"]["background"] = "VAZAMENTO-1"
    plan["scenes"][0]["narrative_role"] = "VAZAMENTO-2"
    plan["metadata"]["source_briefing"] = "VAZAMENTO-3"
    for index in range(200):
        plan[f"extra_{index}"] = "VAZAMENTO-4"
    items = diagnose(plan, rejection(plan))
    assert len(items) == MAX_REPORTED_ERRORS and "omitted" in items[-1]["msg"]
    assert all(len(i.get("hint", "")) <= MAX_HINT_CHARS and len(i["loc"]) <= 120 for i in items)
    assert "VAZAMENTO" not in correction_prompt(items)


# --- structure derived from the real contract ------------------------------------------------

def _deref(schema: dict, node: dict) -> dict:
    while "$ref" in node:
        node = schema["$defs"][node["$ref"].rsplit("/", 1)[-1]]
    return node


def _assert_same_keys(schema: dict, node: dict, value: Any) -> None:
    node = _deref(schema, node)
    if "properties" in node:
        assert list(value) == list(node["properties"])
        for key, child in node["properties"].items():
            if "anyOf" not in child:
                _assert_same_keys(schema, child, value[key])
    elif node.get("type") == "array" and value:
        _assert_same_keys(schema, node["items"], value[0])


def test_skeleton_contains_every_property_of_the_contract() -> None:
    schema = contract_schema()
    _assert_same_keys(schema, schema, plan_skeleton("a" * 64))


def _fill(skeleton: Any, example: Any) -> Any:
    """Replace each slot with the fixture value at the same place."""
    if isinstance(skeleton, dict):
        return {key: _fill(value, example[key]) for key, value in skeleton.items()}
    if isinstance(skeleton, list):
        return [_fill(skeleton[0], item) for item in example] if skeleton else []
    if isinstance(skeleton, str) and PLACEHOLDER_OPEN in skeleton:
        return example
    return skeleton


def test_a_skeleton_filled_with_real_values_is_a_valid_plan(root: Path) -> None:
    example = base_plan()
    skeleton = plan_skeleton("a" * 64)
    scene = skeleton["scenes"][0]
    filled = _fill({**skeleton, "scenes": []}, {**example, "scenes": []})
    filled["scenes"] = [
        {**_fill({k: v for k, v in scene.items() if k not in {"transition", "assets"}}, item),
         "transition": item["transition"], "assets": item["assets"]}
        for item in example["scenes"]
    ]
    validate_plan_data(root, filled)


def test_unfilled_skeleton_is_rejected() -> None:
    rejection(plan_skeleton("a" * 64))


@pytest.mark.parametrize("path", [("project", "title"), ("project", "theme")])
def test_echoed_free_text_placeholder_cannot_pass(root: Path, tmp_path: Path, path: tuple[str, str]) -> None:
    plan = base_plan()
    plan[path[0]][path[1]] = plan_skeleton("a" * 64)[path[0]][path[1]]
    CreativePlan.model_validate(plan)  # the contract alone would accept the echoed slot
    with pytest.raises(CandidateFormatError, match="placeholders") as caught:
        validate_plan_data(root, plan)
    assert caught.value.errors[0]["loc"] == ".".join(path)
    target = tmp_path / "plan.json"
    target.write_text(dumps(plan), encoding="utf-8")
    with pytest.raises(PlannerError, match="placeholders"):
        validate_mvp2b(root, target)


def _objects(node: Any):
    if isinstance(node, dict):
        if "properties" in node:
            yield node
        for value in node.values():
            yield from _objects(value)
    elif isinstance(node, list):
        for value in node:
            yield from _objects(value)


def _conforms(schema: dict, node: dict, value: Any) -> bool:
    """Test-only checker for the keyword subset that matters to these assertions."""
    node = _deref(schema, node)
    if "anyOf" in node:
        return any(_conforms(schema, branch, value) for branch in node["anyOf"])
    if "enum" in node and value not in node["enum"]:
        return False
    kind = node.get("type")
    if kind == "null":
        return value is None
    if kind == "object":
        return (isinstance(value, dict) and set(node["required"]) <= set(value) <= set(node["properties"])
                and all(_conforms(schema, node["properties"][k], v) for k, v in value.items()))
    if kind == "array":
        return isinstance(value, list) and all(_conforms(schema, node["items"], v) for v in value)
    return True


def test_provider_schema_is_derived_strict_and_only_narrows_timing() -> None:
    before = stable_hash(contract_schema())
    schema = provider_schema()
    assert stable_hash(contract_schema()) == before
    committed = json.loads((SOURCE / "schemas" / "creative-plan-v2.schema.json").read_text(encoding="utf-8"))
    assert stable_hash(committed) == before, "the audiovisual contract must not change in R2"
    for node in _objects(schema):
        assert node["additionalProperties"] is False and node["required"] == list(node["properties"])
    original = contract_schema()["$defs"]
    for name, definition in schema["$defs"].items():
        if "enum" in definition:
            assert definition["enum"] == original[name]["enum"]
        else:
            assert list(definition["properties"]) == list(original[name]["properties"])
    assert schema["$defs"]["TimingSettings"]["properties"]["mode"]["enum"] == ["automatic", "narrative"]
    assert schema["$defs"]["CreativeScene"]["properties"]["duration_seconds"] == {"type": "null"}
    assert "title" in schema["$defs"]["CreativeScene"]["properties"], "property names are not annotations"
    assert _conforms(schema, schema, base_plan())
    assert not _conforms(schema, schema, real_stamped(3))
    manual = base_plan()
    manual["video"]["timing"]["mode"] = "manual"
    for item in manual["scenes"]:
        item["duration_seconds"] = 9.0
    CreativePlan.model_validate(manual)  # the contract itself still accepts manual timing
    assert not _conforms(schema, schema, manual)


def test_prompt_carries_structure_invariants_and_no_capability_key_confusion(root: Path) -> None:
    from video_factory.capabilities import build_capabilities

    bundle = build_prompt("Uma história curta sobre um relógio.", "b" * 64, build_capabilities(root))
    for expected in ('"narration_direction"', '"default_transition"', '"background"', f"sha256:{'b' * 64}",
                     "duration_seconds é null", "rain_streaks (version 1.0"):
        assert expected in bundle.user, expected
    for catalog_key in ("timing_modes", "emphasis_levels", "narrative_styles", '"motions"'):
        assert catalog_key not in bundle.user, catalog_key
    assert bundle.response_schema == provider_schema()


# --- structured output: proven support, narrow routing, bounded fallback ---------------------

def structured_routes(chat: Any) -> dict:
    return routes(chat, catalog(supported_parameters=STRUCTURED))


class SequenceOpener(FakeOpener):
    """POSTs consume a queue so that a refusal can be followed by another answer."""

    def __init__(self, listing: bytes, answers: list[Any]):
        super().__init__({("GET", f"{OPENROUTER}/models"): listing})
        self.answers = list(answers)

    def open(self, request: Any, timeout: float | None = None):
        if request.get_method() == "POST":
            self.routes[POST] = self.answers.pop(0)
        return super().open(request, timeout)

    def posts(self) -> list[dict]:
        return [c["body"] for c in self.calls if c["method"] == "POST"]


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(f"{OPENROUTER}/chat/completions", code, "x", Message(), None)


def test_json_schema_is_used_only_with_proven_support_and_requires_parameters(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(structured_routes(chat_body(cost=0)))
    result = plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    sent = opener.calls[1]["body"]
    assert sent["response_format"]["type"] == "json_schema"
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert sent["response_format"]["json_schema"]["schema"] == provider_schema()
    assert sent["provider"] == {"require_parameters": True}
    assert sent["model"].endswith(":free") and "models" not in sent
    manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
    meta = manifest["attempts"][0]["provider_meta"]
    assert meta["response_format"] == "json_schema" and meta["require_parameters"] is True
    assert manifest["prompt"]["response_schema_sha256"] == stable_hash(provider_schema())


@pytest.mark.parametrize(
    "supported", [["response_format"], ["response_format", "temperature"], ["response_format", "structured_output"]]
)
def test_without_proven_support_auto_stays_on_json_object(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch, supported: list[str]
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(routes(chat_body(cost=0), catalog(supported_parameters=supported)))
    plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    sent = opener.calls[1]["body"]
    assert sent["response_format"] == {"type": "json_object"} and "provider" not in sent


def test_explicit_json_schema_without_support_never_posts(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(routes(chat_body()))
    provider = openrouter_provider(opener, monkeypatch, response_format="json_schema")
    with pytest.raises(PlanGenerationError, match="structured_outputs"):
        plan_mvp2b(root, briefing, provider)
    assert [c["method"] for c in opener.calls] == ["GET"]


@pytest.mark.parametrize("code", [400, 404, 422])
def test_refused_schema_falls_back_inside_the_same_call_budget(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = SequenceOpener(catalog(supported_parameters=STRUCTURED), [http_error(code), chat_body(cost=0)])
    result = plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    first, second = opener.posts()
    assert first["response_format"]["type"] == "json_schema"
    assert second["response_format"] == {"type": "json_object"} and "provider" not in second
    assert second["model"] == first["model"] and "models" not in second
    assert result["provider_calls"] == 2
    manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
    assert [a["outcome"] for a in manifest["attempts"]] == ["FORMAT_REJECTED", "VALID"]


def test_fallback_never_exceeds_three_posts_and_only_happens_once(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    bad = json.loads(chat_body(cost=0))
    bad["choices"][0]["message"]["content"] = "not json"
    opener = SequenceOpener(
        catalog(supported_parameters=STRUCTURED), [http_error(400), json.dumps(bad).encode(), http_error(400)] * 2
    )
    with pytest.raises(PlanGenerationError, match="HTTP 400"):
        plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    assert len(opener.posts()) == 3


@pytest.mark.parametrize(("options", "corrections"), [({}, 0), ({"response_format": "json_schema"}, 2)])
def test_no_fallback_without_budget_or_when_the_mode_was_forced(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch, options: dict, corrections: int
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = SequenceOpener(catalog(supported_parameters=STRUCTURED), [http_error(400)] * 3)
    with pytest.raises(PlanGenerationError, match="HTTP 400"):
        plan_mvp2b(
            root, briefing, openrouter_provider(opener, monkeypatch, **options), max_corrections=corrections
        )
    assert len(opener.posts()) == 1


@pytest.mark.parametrize("code", [401, 402, 403, 429, 500, 503])
def test_other_http_failures_never_trigger_a_fallback_call(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = SequenceOpener(catalog(supported_parameters=STRUCTURED), [http_error(code)] * 3)
    with pytest.raises(PlanGenerationError, match=f"HTTP {code}"):
        plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    assert len(opener.posts()) == 1


def test_schema_valid_but_wrong_output_is_still_rejected(
    root: Path, briefing: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Structured output is a hint to the provider; local validation stays authoritative."""
    monkeypatch.setenv(KEY_ENV, SECRET)
    body = json.loads(chat_body(cost=0))
    body["choices"][0]["message"]["content"] = real_text(3)
    opener = SequenceOpener(catalog(supported_parameters=STRUCTURED), [json.dumps(body).encode()] * 3)
    with pytest.raises(PlanGenerationError, match="candidate rejected"):
        plan_mvp2b(root, briefing, openrouter_provider(opener, monkeypatch))
    assert len(opener.posts()) == 3
    assert "duration_seconds=null" in opener.posts()[1]["messages"][-1]["content"]


def test_unverifiable_hosts_get_json_object_unless_the_operator_forces_a_schema() -> None:
    request = PlanRequest("s", "u", None, provider_schema())
    for requested, expected in [("auto", "json_object"), ("json_schema", "json_schema"), ("none", None)]:
        provider = OpenAICompatibleProvider(base_url="http://127.0.0.1:1/v1", model="m", response_format=requested)
        provider.last_preflight = provider.preflight()
        payload: dict = {}
        info = provider._apply_response_format(payload, request)
        assert payload.get("response_format", {}).get("type") == expected
        assert "provider" not in payload and info["require_parameters"] is False


@pytest.mark.parametrize(
    "options", [{"response_format": "yaml"}, {"response_format": "json_schema", "json_mode": False}]
)
def test_response_format_configuration_is_validated(options: dict) -> None:
    with pytest.raises(PlannerError):
        OpenAICompatibleProvider(base_url="http://127.0.0.1:1/v1", model="m", **options)


def test_check_planner_reports_the_planned_response_format(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    opener = FakeOpener(structured_routes(b""))
    monkeypatch.setattr(OpenAICompatibleProvider, "_opener", lambda self: opener)
    code = cli.main(["check-planner", "--base-url", OPENROUTER, "--allow-remote", "--api-key-env", KEY_ENV,
                     "--model", "vendor/model:free"])
    report = json.loads(capsys.readouterr().out)
    assert code == 0 and report["response_format_planned"] == "json_schema"
    assert report["structured_outputs_supported"] is True and [c["method"] for c in opener.calls] == ["GET"]
