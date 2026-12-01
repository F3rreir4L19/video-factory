import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from video_factory.hashing import stable_hash
from video_factory.models import P1ASceneSpec, SceneSpec


ROOT = Path(__file__).resolve().parents[1]


def fixture() -> dict:
    return json.loads((ROOT / "fixtures" / "mvp1.json").read_text(encoding="utf-8"))


def test_fixture_is_strict_and_valid() -> None:
    spec = SceneSpec.model_validate(fixture())
    assert [scene.template.value for scene in spec.scenes] == ["title_card", "pan_zoom", "callout"]
    assert sum(scene.duration_seconds for scene in spec.scenes) == 24


def test_unknown_template_is_rejected() -> None:
    data = fixture()
    data["scenes"][0]["template"] = "execute_python"
    with pytest.raises(ValidationError):
        SceneSpec.model_validate(data)


def test_arbitrary_code_field_is_rejected() -> None:
    data = fixture()
    data["scenes"][0]["code"] = "__import__('os').system('touch /tmp/unsafe')"
    with pytest.raises(ValidationError):
        SceneSpec.model_validate(data)


def test_unknown_preset_and_reordered_templates_are_rejected() -> None:
    data = fixture()
    data["scenes"][1]["visual_preset"] = "remote_url"
    with pytest.raises(ValidationError):
        SceneSpec.model_validate(data)
    reordered = fixture()
    reordered["scenes"][0], reordered["scenes"][1] = reordered["scenes"][1], reordered["scenes"][0]
    with pytest.raises(ValidationError):
        SceneSpec.model_validate(reordered)


def test_fingerprint_is_stable_and_changes_with_input() -> None:
    first = fixture()
    second = copy.deepcopy(first)
    assert stable_hash(first) == stable_hash(copy.deepcopy(first))
    second["scenes"][0]["title"] += "!"
    assert stable_hash(first) != stable_hash(second)


def test_p1a_fixture_is_strict_and_valid() -> None:
    data = json.loads((ROOT / "fixtures" / "p1a.json").read_text(encoding="utf-8"))
    spec = P1ASceneSpec.model_validate(data)
    assert spec.voice.provider == "kokoro-onnx"
    assert spec.voice.preset == "pf_dora"
    assert spec.captions.max_words_per_group == 5


def test_p1a_rejects_unreviewed_remote_provider() -> None:
    data = json.loads((ROOT / "fixtures" / "p1a.json").read_text(encoding="utf-8"))
    data["voice"]["provider"] = "paid-cloud-tts"
    with pytest.raises(ValidationError):
        P1ASceneSpec.model_validate(data)

