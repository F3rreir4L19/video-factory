import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from video_factory.models import AssetCatalog, CreativePlan
from video_factory.pipeline_mvp2a import MVP2APipeline, approve_mvp2a, load_asset_catalog


ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "fixtures" / "mvp2a-first-story.json"


def fixture() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def test_mvp2a_fixture_is_strict_complete_and_original() -> None:
    spec = CreativePlan.model_validate(fixture())
    assert len(spec.scenes) == 14
    assert spec.project.desired_duration_seconds == 150
    assert spec.video.timing_strategy == "audio_first"
    assert spec.video.visual_offset_frames == -4
    assert spec.metadata.originality_declaration is True
    assert spec.project.full_script == "\n\n".join(scene.narration for scene in spec.scenes)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("voice", "provider"), "paid-cloud"),
        (("scenes", 0, "template"), "remote_component"),
        (("scenes", 0, "motion"), "javascript"),
        (("scenes", 0, "assets", 0, "asset_id"), "../secret"),
        (("video", "timing_strategy"), "visual_first"),
        (("video", "visual_offset_frames"), -5),
    ],
)
def test_mvp2a_rejects_non_allowlisted_configuration(
    path: tuple[str | int, ...], value: object
) -> None:
    data = fixture()
    target = data
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        CreativePlan.model_validate(data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("code", "__import__('os').system('false')"),
        ("component", "ArbitraryReactComponent"),
        ("asset_url", "https://example.invalid/image.png"),
        ("path", "/etc/passwd"),
        ("shell", "touch /tmp/unsafe"),
    ],
)
def test_mvp2a_rejects_executable_url_path_and_extra_fields(field: str, value: str) -> None:
    data = fixture()
    data["scenes"][0][field] = value
    with pytest.raises(ValidationError):
        CreativePlan.model_validate(data)

    embedded = fixture()
    embedded["scenes"][0]["narration"] = f"Texto seguro seguido por {value}"
    if field in {"code", "asset_url"}:
        with pytest.raises(ValidationError):
            CreativePlan.model_validate(embedded)


def test_asset_catalog_is_complete_and_resolves_every_reference() -> None:
    spec = CreativePlan.model_validate(fixture())
    path, catalog = load_asset_catalog(ROOT, spec)
    assert path == ROOT / "library" / "assets" / "catalog.json"
    assert isinstance(catalog, AssetCatalog)
    assert len(catalog.assets) == 6
    assert {item.license for item in catalog.assets} == {"MIT"}


def test_mvp2a_requires_approval_and_rejects_changed_plan(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="missing production approval"):
        MVP2APipeline(ROOT, PLAN, tmp_path / "missing.json")

    approval = tmp_path / "approval.json"
    approve_mvp2a(ROOT, PLAN, "Automated fixture gate", approval)
    changed = copy.deepcopy(fixture())
    changed["project"]["title"] = "O andar alterado"
    changed_path = tmp_path / "changed.json"
    changed_path.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Approval hash does not match"):
        MVP2APipeline(ROOT, changed_path, approval)


def test_mvp2a_schema_is_committed_and_current() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "creative-plan-v2.schema.json").read_text(encoding="utf-8")
    )
    assert schema == CreativePlan.model_json_schema()
