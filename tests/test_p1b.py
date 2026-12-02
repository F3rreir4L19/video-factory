import copy
import inspect
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from video_factory.audio import compose_timeline_audio
from video_factory.models import P1BSceneSpec
from video_factory.narration import resolve_kokoro_direction
from video_factory.providers.tts_espeak import EspeakNgTTS
from video_factory.providers.tts_kokoro import KokoroOnnxTTS, _load_deterministic_kokoro
from video_factory.timing import resolve_timeline


ROOT = Path(__file__).resolve().parents[1]


def load_fixture(name: str = "p1b-informative.json") -> dict:
    return json.loads((ROOT / "fixtures" / name).read_text(encoding="utf-8"))


def fake_timings(*durations: float) -> dict:
    return {"scenes": [{"raw_duration_seconds": value} for value in durations]}


def test_p1b_fixtures_are_strict_and_use_adaptive_modes() -> None:
    informative = P1BSceneSpec.model_validate(load_fixture())
    story = P1BSceneSpec.model_validate(load_fixture("p1b-story.json"))
    assert informative.video.timing.mode == "automatic"
    assert story.video.timing.mode == "narrative"
    assert informative.video.narration_direction.profile == "documentary"
    assert story.video.narration_direction.profile == "suspense"


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("voice", "provider"), "paid-cloud-tts"),
        (("video", "default_transition", "type"), "execute_python"),
        (("video", "default_transition", "easing"), "javascript"),
        (("video", "narration_direction", "profile"), "remote-model"),
    ],
)
def test_p1b_rejects_non_allowlisted_values(path: tuple[str, ...], value: str) -> None:
    data = load_fixture()
    target = data
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        P1BSceneSpec.model_validate(data)


def test_p1b_rejects_code_url_and_invalid_emphasis() -> None:
    code = load_fixture()
    code["scenes"][0]["code"] = "__import__('os').system('false')"
    with pytest.raises(ValidationError):
        P1BSceneSpec.model_validate(code)
    asset = load_fixture()
    asset["scenes"][0]["asset_url"] = "https://example.invalid/payload"
    with pytest.raises(ValidationError):
        P1BSceneSpec.model_validate(asset)
    emphasis = load_fixture()
    emphasis["scenes"][1]["narration_direction"]["emphases"][0][
        "end_word_index"
    ] = 999
    with pytest.raises(ValidationError):
        P1BSceneSpec.model_validate(emphasis)


def test_manual_timing_requires_explicit_durations() -> None:
    data = load_fixture()
    data["video"]["timing"]["mode"] = "manual"
    with pytest.raises(ValidationError):
        P1BSceneSpec.model_validate(data)
    for scene in data["scenes"]:
        scene["duration_seconds"] = 10.0
    spec = P1BSceneSpec.model_validate(data)
    plan = resolve_timeline(spec, fake_timings(5.0, 5.0, 5.0))
    overlap_frames = 15 + 18
    assert plan["total_frames"] == 30 * 30 - overlap_frames
    assert plan["checks"]["speech_not_truncated"]


def test_automatic_and_narrative_timing_follow_audio_and_overlap() -> None:
    automatic = P1BSceneSpec.model_validate(load_fixture())
    short = resolve_timeline(automatic, fake_timings(3.0, 4.0, 5.0))
    long = resolve_timeline(automatic, fake_timings(6.0, 7.0, 8.0))
    assert long["total_frames"] > short["total_frames"]
    assert short["scenes"][1]["start_frame"] == short["scenes"][0]["span_frames"]
    assert (
        short["scenes"][0]["end_frame"]
        - short["scenes"][0]["transition"]["duration_frames"]
        == short["scenes"][1]["start_frame"]
    )

    story = P1BSceneSpec.model_validate(load_fixture("p1b-story.json"))
    narrative = resolve_timeline(story, fake_timings(3.0, 4.0, 5.0))
    assert narrative["scenes"][0]["leading_safety_frames"] > short["scenes"][0][
        "leading_safety_frames"
    ]


def test_timing_refuses_to_cut_speech() -> None:
    spec = P1BSceneSpec.model_validate(load_fixture())
    with pytest.raises(RuntimeError, match="refusing to cut speech"):
        resolve_timeline(spec, fake_timings(20.0, 4.0, 4.0))


def test_kokoro_applies_only_declared_speed_capability() -> None:
    spec = P1BSceneSpec.model_validate(load_fixture())
    direction = spec.scenes[1].narration_direction
    assert direction is not None
    resolved = resolve_kokoro_direction(direction, spec.voice.speed)
    assert resolved["applied"] == {"speed": 0.95}
    assert resolved["capabilities"]["speed"] is True
    assert resolved["capabilities"]["emphasis"] is False
    assert "emphasis" in resolved["unsupported"]
    assert "profile" in resolved["unsupported"]
    assert KokoroOnnxTTS.capabilities.speed is True
    assert EspeakNgTTS.capabilities.speed is True
    assert EspeakNgTTS.capabilities.emphasis is False


def test_kokoro_adapter_pins_deterministic_cpu_execution() -> None:
    source = inspect.getsource(_load_deterministic_kokoro)
    assert "ort.set_seed(0)" in source
    assert "ORT_SEQUENTIAL" in source
    assert 'session.use_deterministic_compute", "1"' in source
    assert "intra_op_num_threads = 1" in source
    assert "inter_op_num_threads = 1" in source
    assert 'providers=["CPUExecutionProvider"]' in source
    assert (
        KokoroOnnxTTS.p1b_version
        == "0.6.1-provider-p1b-v4-location-independent"
    )


def test_audio_compositor_preserves_impulses_after_configured_margin(
    tmp_path: Path,
) -> None:
    np = pytest.importorskip("numpy")
    sf = pytest.importorskip("soundfile")
    raw = np.zeros(4_800, dtype=np.float32)
    raw[0:20] = 0.5
    raw[-20:] = -0.5
    source = tmp_path / "raw.wav"
    sf.write(source, raw, 48_000, subtype="PCM_16")
    timeline = {
        "fps": 30,
        "total_seconds": 0.5,
        "scenes": [
            {
                "leading_safety_frames": 3,
                "span_frames": 15,
            }
        ],
    }
    output = tmp_path / "composed.wav"
    details = compose_timeline_audio([source], timeline, output)
    samples, rate = sf.read(output)
    active = np.flatnonzero(np.abs(samples) >= np.max(np.abs(samples)) * 0.001)
    assert active[0] / rate == pytest.approx(0.1, abs=0.01)
    assert active[-1] / rate >= 0.19
    assert details["speech_crossfade"] is False
    source_text = inspect.getsource(compose_timeline_audio)
    assert "silenceremove" not in source_text
    assert "acrossfade" not in source_text
