import json
from pathlib import Path

import pytest

from video_factory.qa import probe


ROOT = Path(__file__).resolve().parents[1]
VIDEO = ROOT / "build" / "video" / "video-factory-mvp1.mp4"


@pytest.mark.skipif(not VIDEO.is_file(), reason="run-mvp1 has not generated the integration artifact")
def test_generated_video_contract() -> None:
    data = probe(VIDEO)
    streams = data["streams"]
    video = next(stream for stream in streams if stream["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert video["r_frame_rate"] == "30/1"
    assert any(stream["codec_type"] == "audio" and stream["codec_name"] == "aac" for stream in streams)
    assert any(stream["codec_type"] == "subtitle" and stream["codec_name"] == "mov_text" for stream in streams)
    assert 20 <= float(data["format"]["duration"]) <= 40


@pytest.mark.skipif(not (ROOT / "build" / "logs").is_dir(), reason="no integration logs yet")
def test_every_jsonl_log_line_is_valid_json() -> None:
    logs = sorted((ROOT / "build" / "logs").glob("*.jsonl"))
    assert logs
    for path in logs:
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            assert record["timestamp"]
            assert record["event"]
            assert record["run_id"]


def test_versioned_schema_is_committed() -> None:
    schema = json.loads((ROOT / "schemas" / "scene-spec-v1.schema.json").read_text(encoding="utf-8"))
    assert schema["title"] == "SceneSpec"
    assert schema["additionalProperties"] is False


def test_p1a_versioned_schema_is_committed() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "scene-spec-v1.1.schema.json").read_text(encoding="utf-8")
    )
    assert schema["title"] == "P1ASceneSpec"
    assert schema["additionalProperties"] is False


def test_p1b_versioned_schema_is_committed_and_current() -> None:
    from video_factory.models import P1BSceneSpec

    schema = json.loads(
        (ROOT / "schemas" / "scene-spec-v1.2.schema.json").read_text(encoding="utf-8")
    )
    assert schema == P1BSceneSpec.model_json_schema()
    assert schema["title"] == "P1BSceneSpec"
    assert schema["additionalProperties"] is False


def test_p1c_versioned_schema_is_committed_and_current() -> None:
    from video_factory.models import P1CExperimentSpec

    schema = json.loads(
        (ROOT / "schemas" / "p1c-experiment-v1.schema.json").read_text(
            encoding="utf-8"
        )
    )
    assert schema == P1CExperimentSpec.model_json_schema()
    assert schema["title"] == "P1CExperimentSpec"
    assert schema["additionalProperties"] is False


@pytest.mark.skipif(
    not (ROOT / "build" / "video" / "video-factory-p1b-p1b-informative.mp4").is_file()
    or not (ROOT / "build" / "video" / "video-factory-p1b-p1b-story.mp4").is_file(),
    reason="P1-B demonstration videos have not been generated",
)
def test_generated_p1b_demonstrations_match_their_timelines() -> None:
    for name in ("p1b-informative", "p1b-story"):
        video = ROOT / "build" / "video" / f"video-factory-p1b-{name}.mp4"
        timeline = json.loads(
            (ROOT / "build" / "p1b" / name / "timing" / "timeline-plan.json").read_text(
                encoding="utf-8"
            )
        )
        report = json.loads(
            (ROOT / "build" / "p1b" / name / "qa" / "qa-report.json").read_text(
                encoding="utf-8"
            )
        )
        data = probe(video)
        assert report["status"] == "PASS"
        assert report["audio_boundary_status"] == "PASS"
        assert abs(float(data["format"]["duration"]) - timeline["total_seconds"]) <= 0.15
        assert all(timeline["checks"].values())


@pytest.mark.skipif(
    not (ROOT / "build" / "p1c-comparison" / "manifest.json").is_file(),
    reason="P1-C comparison directory has not been generated",
)
def test_generated_p1c_comparison_is_complete_and_decodable() -> None:
    manifest = json.loads(
        (ROOT / "build" / "p1c-comparison" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["technical_status"] == "PASS"
    assert manifest["subjective_quality_status"] == "NOT_DONE"
    assert len(manifest["voices"]) == 3
    assert len(manifest["profiles"]) == 5
    assert len(manifest["timing_variants"]) == 3
    assert not any(manifest["controls"].values())
    for item in [*manifest["voices"], *manifest["profiles"]]:
        assert Path(item["path"]).is_file()
    for variant in manifest["timing_variants"]:
        video = Path(variant["video"])
        report = json.loads(Path(variant["qa_report"]).read_text(encoding="utf-8"))
        data = probe(video)
        assert report["status"] == "PASS"
        assert report["audio_boundary_status"] == "PASS"
        assert abs(float(data["format"]["duration"]) - variant["duration_seconds"]) <= 0.15
        assert any(stream["codec_type"] == "audio" for stream in data["streams"])
        assert any(stream["codec_type"] == "subtitle" for stream in data["streams"])

