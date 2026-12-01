import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from video_factory.models import P1CExperimentSpec
from video_factory.timing import retime_visual_cues


ROOT = Path(__file__).resolve().parents[1]


def fixture() -> dict:
    return json.loads(
        (ROOT / "fixtures" / "p1c-experiments.json").read_text(encoding="utf-8")
    )


def timeline() -> dict:
    return {
        "fps": 30,
        "total_frames": 300,
        "total_seconds": 10.0,
        "checks": {"speech_not_truncated": True},
        "scenes": [
            {
                "scene_index": 0,
                "start_frame": 0,
                "start_seconds": 0.0,
                "duration_frames": 170,
                "duration_seconds": 5.666667,
                "end_frame": 170,
                "end_seconds": 5.666667,
                "span_frames": 155,
                "span_seconds": 5.166667,
                "speech_start_frame": 15,
                "speech_start_seconds": 0.5,
                "speech_end_frame": 130,
                "speech_end_seconds": 4.333333,
                "leading_safety_frames": 15,
                "trailing_safety_frames": 25,
                "transition": {
                    "type": "crossfade",
                    "duration_frames": 15,
                    "duration_seconds": 0.5,
                    "easing": "linear",
                },
            },
            {
                "scene_index": 1,
                "start_frame": 155,
                "start_seconds": 5.166667,
                "duration_frames": 145,
                "duration_seconds": 4.833333,
                "end_frame": 300,
                "end_seconds": 10.0,
                "span_frames": 145,
                "span_seconds": 4.833333,
                "speech_start_frame": 175,
                "speech_start_seconds": 5.833333,
                "speech_end_frame": 260,
                "speech_end_seconds": 8.666667,
                "leading_safety_frames": 20,
                "trailing_safety_frames": 40,
                "transition": {
                    "type": "cut",
                    "duration_frames": 0,
                    "duration_seconds": 0.0,
                    "easing": "linear",
                },
            },
        ],
    }


def test_p1c_fixture_is_strict_complete_and_separates_controls() -> None:
    spec = P1CExperimentSpec.model_validate(fixture())
    assert spec.voice_presets == ["pf_dora", "pm_alex", "pm_santa"]
    assert len(spec.profiles) == 5
    assert [item.strategy.value for item in spec.timing_variants] == [
        "baseline",
        "visual_first",
        "audio_first",
    ]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("source_fixture",), "remote-project"),
        (("voice_presets", 0), "paid-cloud"),
        (("timing_variants", 1, "strategy"), "execute_code"),
        (("timing_variants", 1, "offset_seconds"), -0.2),
        (("timing_variants", 2, "offset_seconds"), 0.15),
    ],
)
def test_p1c_rejects_unknown_or_inconsistent_configuration(
    path: tuple[str | int, ...], value: object
) -> None:
    data = fixture()
    target = data
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        P1CExperimentSpec.model_validate(data)


def test_retime_visual_cues_preserves_audio_clock_and_transition_geometry() -> None:
    source = timeline()
    baseline = retime_visual_cues(source, None)
    visual_first = retime_visual_cues(source, 0.2)
    audio_first = retime_visual_cues(source, -0.15)

    assert baseline["scenes"][0]["start_frame"] == 0
    assert baseline["av_sync"]["actual_offsets_seconds"] == [0.5, 0.666667]
    assert visual_first["av_sync"]["actual_offsets_seconds"] == [0.2, 0.2]
    assert audio_first["av_sync"]["actual_offsets_seconds"] == pytest.approx(
        [-0.133333, -0.133333], abs=1e-6
    )
    for retimed in (visual_first, audio_first):
        assert [scene["speech_start_frame"] for scene in retimed["scenes"]] == [15, 175]
        first, second = retimed["scenes"]
        assert (
            first["end_frame"] - first["transition"]["duration_frames"]
            == second["start_frame"]
        )
        assert first["speech_end_frame"] <= second["speech_start_frame"]
        assert all(retimed["checks"].values())


def test_retime_does_not_mutate_authoritative_source() -> None:
    source = timeline()
    before = copy.deepcopy(source)
    retime_visual_cues(source, -0.15)
    assert source == before

