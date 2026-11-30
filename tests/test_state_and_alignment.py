import json
from pathlib import Path

from video_factory.hashing import sha256_file
from video_factory.models import SceneSpec
from video_factory.providers.alignment_scene import SceneAlignment
from video_factory.state import StateStore


ROOT = Path(__file__).resolve().parents[1]


def load_spec() -> SceneSpec:
    data = json.loads((ROOT / "fixtures" / "mvp1.json").read_text(encoding="utf-8"))
    return SceneSpec.model_validate(data)


def test_alignment_has_ordered_scene_cues(tmp_path: Path) -> None:
    output = tmp_path / "captions.srt"
    details = SceneAlignment().align(load_spec(), output)
    text = output.read_text(encoding="utf-8")
    assert details == {
        "provider": "scene-boundaries",
        "language": "pt-BR",
        "granularity": "scene",
        "cue_count": 3,
        "word_level": False,
    }
    assert "00:00:00,000 --> 00:00:08,000" in text
    assert "00:00:08,000 --> 00:00:16,000" in text
    assert "00:00:16,000 --> 00:00:24,000" in text


def test_cache_requires_matching_file_content(tmp_path: Path) -> None:
    state = StateStore(tmp_path / "state.sqlite3")
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("valid", encoding="utf-8")
    state.begin_run("run", "input")
    state.start_step("run", "step", "key")
    state.finish_step("run", "step", [artifact], {"ok": True})
    assert state.cache_status("run", "step", "key", [artifact]).valid
    artifact.write_text("changed", encoding="utf-8")
    assert state.cache_status("run", "step", "key", [artifact]).reason == "size_changed"
    artifact.unlink()
    assert state.cache_status("run", "step", "key", [artifact]).reason == "missing_output"
    state.close()


def test_artifact_sha_is_recorded(tmp_path: Path) -> None:
    state = StateStore(tmp_path / "state.sqlite3")
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    state.begin_run("run", "input")
    state.start_step("run", "step", "key")
    state.finish_step("run", "step", [artifact], {})
    row = state.db.execute("SELECT sha256 FROM artifacts").fetchone()
    assert row["sha256"] == sha256_file(artifact)
    state.close()

