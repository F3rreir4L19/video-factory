"""Contract/catalog/compat tests for MVP2-B (offline; no provider involved)."""

import copy
import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from video_factory.capabilities import CAPABILITIES_SNAPSHOT, build_capabilities
from video_factory.hashing import sha256_file, stable_hash
from video_factory.models import AssetId, CreativePlan, ProductionApproval

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "fixtures" / "mvp2a-first-story.json"
SCHEMA = json.loads((ROOT / "schemas" / "creative-plan-v2.schema.json").read_text(encoding="utf-8"))
RENDERER = (ROOT / "renderer" / "src" / "video.tsx").read_text(encoding="utf-8")


def fixture() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def renderer_union(name: str) -> set[str]:
    match = re.search(rf"type {name} =([^;]+);", RENDERER)
    assert match, f"renderer type {name} not found"
    return set(re.findall(r"'([a-z0-9_]+)'", match.group(1)))


def schema_enum(name: str) -> list[str]:
    return SCHEMA["$defs"][name]["enum"]


def test_capabilities_are_deterministic_and_snapshot_is_current() -> None:
    first = build_capabilities(ROOT)
    assert first == build_capabilities(ROOT)
    committed = json.loads((ROOT / CAPABILITIES_SNAPSHOT).read_text(encoding="utf-8"))
    assert committed == first, "run: video-factory export-capabilities"


def test_capabilities_match_committed_json_schema() -> None:
    caps = build_capabilities(ROOT)
    assert caps["creative_plan"]["json_schema_sha256"] == stable_hash(SCHEMA)
    assert caps["scenes"]["templates"] == schema_enum("CreativeTemplateName")
    assert caps["scenes"]["visual_presets"] == schema_enum("CreativeVisualPreset")
    assert caps["scenes"]["motions"] == schema_enum("MotionPreset")
    assert caps["scenes"]["narrative_roles"] == schema_enum("NarrativeRole")
    assert caps["transitions"]["types"] == schema_enum("TransitionType")
    assert caps["transitions"]["easing"] == schema_enum("EasingPreset")
    assert caps["narration"]["profiles"] == schema_enum("NarrationProfile")
    assert caps["provenance"]["planner_kinds"] == schema_enum("PlannerKind")
    project = SCHEMA["$defs"]["CreativeProject"]["properties"]["desired_duration_seconds"]
    assert caps["project"]["desired_duration_seconds"] == {
        "minimum": project["minimum"],
        "maximum": project["maximum"],
    }
    assert (caps["project"]["desired_duration_seconds"]["minimum"], caps["project"]["desired_duration_seconds"]["maximum"]) == (120, 180)
    assert caps["video"]["fps"] == 30 and (caps["video"]["width"], caps["video"]["height"]) == (1080, 1920)


def test_asset_catalog_matches_catalog_file_and_enum() -> None:
    caps = build_capabilities(ROOT)
    on_disk = json.loads((ROOT / "library" / "assets" / "catalog.json").read_text(encoding="utf-8"))
    assert caps["assets"]["catalog_version"] == on_disk["catalog_version"]
    assert caps["assets"]["catalog_sha256"] == sha256_file(ROOT / "library" / "assets" / "catalog.json")
    ids = [item["asset_id"] for item in caps["assets"]["items"]]
    assert sorted(ids) == sorted(item["asset_id"] for item in on_disk["assets"])
    assert set(ids) == {item.value for item in AssetId}
    assert {item["license"] for item in caps["assets"]["items"]} == {"MIT"}


def test_every_offered_capability_exists_in_the_renderer() -> None:
    caps = build_capabilities(ROOT)
    assert set(caps["scenes"]["templates"]) <= renderer_union("TemplateName")
    assert set(caps["scenes"]["visual_presets"]) <= renderer_union("VisualPreset")
    assert set(caps["scenes"]["motions"]) == renderer_union("MotionPreset")
    assert {item["asset_id"] for item in caps["assets"]["items"]} == renderer_union("AssetId")
    assert set(caps["transitions"]["types"]) == renderer_union("TransitionType")
    assert set(caps["transitions"]["easing"]) == renderer_union("EasingPreset")


def test_existing_fixture_only_uses_offered_capabilities() -> None:
    caps = build_capabilities(ROOT)
    plan = fixture()
    assert plan["video"]["timing"]["mode"] in caps["video"]["timing_modes"]
    assert plan["voice"]["preset"] in caps["voice"]["presets"]
    offered = {(item["asset_id"], item["version"]) for item in caps["assets"]["items"]}
    for scene in plan["scenes"]:
        assert scene["template"] in caps["scenes"]["templates"]
        assert scene["visual_preset"] in caps["scenes"]["visual_presets"]
        assert scene["motion"] in caps["scenes"]["motions"]
        assert scene["narrative_role"] in caps["scenes"]["narrative_roles"]
        assert {(a["asset_id"], a["version"]) for a in scene["assets"]} <= offered
        if scene["transition"]:
            assert scene["transition"]["type"] in caps["transitions"]["types"]


def test_unsupported_tts_controls_are_reported_not_pretended() -> None:
    narration = build_capabilities(ROOT)["narration"]
    assert narration["tts_applied_controls"] == ["speed"]
    assert {"profile", "intensity", "intent", "emphasis"} <= set(narration["tts_accepted_but_not_applied"])


# --- compatibility of the MVP2-B provenance evolution -----------------------------

def test_legacy_mvp2a_plan_receipt_and_hash_are_untouched() -> None:
    CreativePlan.model_validate(fixture())
    receipt = ProductionApproval.model_validate_json(
        (ROOT / "approvals" / "mvp2a-first-story.approval.json").read_text(encoding="utf-8")
    )
    assert receipt.plan_sha256 == sha256_file(PLAN)


def test_new_provenance_values_are_accepted() -> None:
    data = fixture()
    data["metadata"].update(
        planner="openai_compatible",
        prompt_version="mvp2b-creative-plan-v1",
        source_briefing="sha256:" + "a" * 64,
    )
    CreativePlan.model_validate(data)


@pytest.mark.parametrize(
    "value",
    [
        "../../etc/passwd",
        "/etc/passwd",
        "briefing/other.md",
        "briefing/mvp2a-first-story.md/../x",
        "sha256:" + "A" * 64,
        "sha256:" + "a" * 63,
        "sha256:" + "a" * 65,
        "https://example.invalid/x",
        "file:///etc/passwd",
        "sha256:" + "a" * 64 + "\n; rm -rf /",
    ],
)
def test_source_briefing_rejects_free_paths_and_urls(value: str) -> None:
    data = fixture()
    data["metadata"]["source_briefing"] = value
    with pytest.raises(ValidationError):
        CreativePlan.model_validate(data)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("metadata", "planner"), "llama"),
        (("metadata", "prompt_version"), "mvp2z-unknown"),
        (("metadata", "originality_declaration"), False),
        (("project", "desired_duration_seconds"), 119),
        (("project", "desired_duration_seconds"), 181),
        (("metadata", "extra"), "x"),
    ],
)
def test_other_provenance_and_duration_limits_were_not_relaxed(path: tuple[str, str], value: object) -> None:
    data = copy.deepcopy(fixture())
    data[path[0]][path[1]] = value
    with pytest.raises(ValidationError):
        CreativePlan.model_validate(data)
