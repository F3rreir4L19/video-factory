import json
import re
from pathlib import Path

import pytest

from video_factory.models import P1ASceneSpec
from video_factory.providers.alignment_kokoro import (
    KokoroDurationAlignment,
    assign_caption_groups,
    validate_word_timings,
)


ROOT = Path(__file__).resolve().parents[1]


def load_spec() -> P1ASceneSpec:
    data = json.loads((ROOT / "fixtures" / "p1a.json").read_text(encoding="utf-8"))
    return P1ASceneSpec.model_validate(data)


def synthetic_timings(spec: P1ASceneSpec) -> dict:
    scenes = []
    for scene_index, scene in enumerate(spec.scenes):
        tokens = re.findall(r"\S+", scene.narration)
        timings = []
        cursor = 0.2
        for index, _token in enumerate(tokens):
            timings.append({"phoneme": "a", "start": cursor, "end": cursor + 0.18})
            cursor += 0.2
            if index + 1 < len(tokens):
                timings.append({"phoneme": " ", "start": cursor - 0.02, "end": cursor})
        scenes.append(
            {
                "scene_index": scene_index,
                "phoneme_group_count": len(tokens),
                "source_tokens": [
                    {"text": token, "phoneme_group_count": 1} for token in tokens
                ],
                "phoneme_timings": timings,
            }
        )
    return {
        "timing_kind": "model_predicted_phoneme_duration",
        "scenes": scenes,
    }


def test_word_alignment_has_exact_coverage_and_three_formats(tmp_path: Path) -> None:
    spec = load_spec()
    timing_input = tmp_path / "phonemes.json"
    words = tmp_path / "words.json"
    srt = tmp_path / "captions.srt"
    ass = tmp_path / "captions.ass"
    timing_input.write_text(
        json.dumps(synthetic_timings(spec), ensure_ascii=False),
        encoding="utf-8",
    )

    details = KokoroDurationAlignment().align(spec, timing_input, words, srt, ass)
    payload = json.loads(words.read_text(encoding="utf-8"))
    expected_count = sum(len(re.findall(r"\S+", scene.narration)) for scene in spec.scenes)
    assert details["word_count"] == expected_count
    assert details["quality_status"] == "NOT_DONE"
    assert payload["checks"]["lexical_coverage"] == 1.0
    assert payload["checks"]["monotonic"] is True
    assert payload["independent_forced_alignment"] is False
    assert "-->" in srt.read_text(encoding="utf-8")
    assert "{\\k" in ass.read_text(encoding="utf-8")


def test_caption_group_limits_are_enforced() -> None:
    words = [
        {"text": text, "scene_index": 0, "start": index, "end": index + 0.5}
        for index, text in enumerate(["um", "grupo", "curto", "e", "seguro", "agora"])
    ]
    grouped = assign_caption_groups(words, max_words=3, max_characters=14)
    for group_index in {word["group_index"] for word in grouped}:
        group = [word for word in grouped if word["group_index"] == group_index]
        assert len(group) <= 3
        assert len(" ".join(word["text"] for word in group)) <= 14


def test_timing_validator_rejects_overlap() -> None:
    with pytest.raises(ValueError, match="overlaps or regresses"):
        validate_word_timings(
            [
                {"start": 0.1, "end": 0.5},
                {"start": 0.4, "end": 0.8},
            ],
            1.0,
        )
