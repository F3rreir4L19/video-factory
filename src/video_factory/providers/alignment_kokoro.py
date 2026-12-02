from __future__ import annotations

import json
import math
import unicodedata
from pathlib import Path

from video_factory.models import CreativePlan, P1ASceneSpec, P1BSceneSpec


def _atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(value, encoding="utf-8")
    temporary.replace(path)


def _atomic_json(path: Path, value: object) -> None:
    _atomic_text(
        path,
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


def _timestamp(seconds: float, decimal: str = ",") -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}{decimal}{millis:03d}"


def _ass_timestamp(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100))
    hours, remainder = divmod(centiseconds, 360_000)
    minutes, remainder = divmod(remainder, 6_000)
    whole_seconds, cents = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{whole_seconds:02d}.{cents:02d}"


def _normalized_token(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


def _group_phoneme_timings(timings: list[dict]) -> list[dict]:
    groups: list[dict] = []
    current: list[dict] = []
    for timing in timings:
        if timing["phoneme"] == " ":
            if current:
                groups.append(
                    {
                        "start": min(item["start"] for item in current),
                        "end": max(item["end"] for item in current),
                    }
                )
                current = []
        else:
            current.append(timing)
    if current:
        groups.append(
            {
                "start": min(item["start"] for item in current),
                "end": max(item["end"] for item in current),
            }
        )
    return groups


def validate_word_timings(words: list[dict], duration_seconds: float) -> dict:
    if not words:
        raise ValueError("Word alignment is empty")
    previous_end = 0.0
    for index, word in enumerate(words):
        start = word["start"]
        end = word["end"]
        if not (math.isfinite(start) and math.isfinite(end)):
            raise ValueError(f"Word {index} has a non-finite timestamp")
        if start < 0 or end > duration_seconds + 1e-6 or start >= end:
            raise ValueError(f"Word {index} has invalid bounds {start:.6f}..{end:.6f}")
        if start + 1e-6 < previous_end:
            raise ValueError(
                f"Word {index} overlaps or regresses: {start:.6f} < {previous_end:.6f}"
            )
        previous_end = end
    return {
        "finite": True,
        "monotonic": True,
        "non_overlapping": True,
        "within_video_bounds": True,
    }


def assign_caption_groups(
    words: list[dict], max_words: int, max_characters: int
) -> list[dict]:
    grouped: list[dict] = []
    group_index = 0
    for scene_index in sorted({word["scene_index"] for word in words}):
        scene_words = [word for word in words if word["scene_index"] == scene_index]
        current: list[dict] = []
        current_characters = 0
        for word in scene_words:
            addition = len(word["text"]) + (1 if current else 0)
            if current and (
                len(current) >= max_words
                or current_characters + addition > max_characters
            ):
                for item in current:
                    grouped.append({**item, "group_index": group_index})
                group_index += 1
                current = []
                current_characters = 0
                addition = len(word["text"])
            current.append(word)
            current_characters += addition
        if current:
            for item in current:
                grouped.append({**item, "group_index": group_index})
            group_index += 1
    return grouped


def _srt(words: list[dict], video_duration: float) -> str:
    cues: list[str] = []
    group_ids = sorted({word["group_index"] for word in words})
    for cue_number, group_id in enumerate(group_ids, start=1):
        group = [word for word in words if word["group_index"] == group_id]
        next_groups = [
            word for word in words if word["group_index"] > group_id
        ]
        end = min(
            group[-1]["end"] + 0.12,
            next_groups[0]["start"] if next_groups else video_duration,
            video_duration,
        )
        cues.append(
            f"{cue_number}\n{_timestamp(group[0]['start'])} --> {_timestamp(end)}\n"
            f"{' '.join(word['text'] for word in group)}\n"
        )
    return "\n".join(cues)


def _ass_escape(value: str) -> str:
    return value.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _ass(words: list[dict], video_duration: float) -> str:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,DejaVu Sans,48,&H00FFFFFF,&H0000D4FF,&H00100701,&HAA100701,-1,0,0,0,100,100,0,0,3,2,0,2,70,70,104,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = []
    group_ids = sorted({word["group_index"] for word in words})
    for group_id in group_ids:
        group = [word for word in words if word["group_index"] == group_id]
        next_groups = [word for word in words if word["group_index"] > group_id]
        end = min(
            group[-1]["end"] + 0.12,
            next_groups[0]["start"] if next_groups else video_duration,
            video_duration,
        )
        parts = []
        for index, word in enumerate(group):
            next_start = group[index + 1]["start"] if index + 1 < len(group) else end
            duration_cs = max(1, round((next_start - word["start"]) * 100))
            parts.append(r"{\k" + str(duration_cs) + "}" + _ass_escape(word["text"]))
        lines.append(
            f"Dialogue: 0,{_ass_timestamp(group[0]['start'])},{_ass_timestamp(end)},"
            f"Karaoke,,0,0,0,,{' '.join(parts)}"
        )
    return header + "\n".join(lines) + "\n"


class KokoroDurationAlignment:
    name = "kokoro-duration-projection"
    version = "1"

    def align(
        self,
        spec: P1ASceneSpec,
        timing_input: Path,
        words_output: Path,
        srt_output: Path,
        ass_output: Path,
    ) -> dict:
        timing_payload = json.loads(timing_input.read_text(encoding="utf-8"))
        if timing_payload.get("timing_kind") != "model_predicted_phoneme_duration":
            raise RuntimeError("Unexpected Kokoro timing artifact")

        words: list[dict] = []
        expected_tokens = 0
        scene_offset = 0.0
        for scene, source in zip(spec.scenes, timing_payload["scenes"], strict=True):
            phoneme_groups = _group_phoneme_timings(source["phoneme_timings"])
            if len(phoneme_groups) != source["phoneme_group_count"]:
                raise RuntimeError(
                    f"Scene {source['scene_index'] + 1} timing groups do not match "
                    "the phonemized utterance"
                )
            cursor = 0
            for source_index, token in enumerate(source["source_tokens"]):
                count = token["phoneme_group_count"]
                if count <= 0:
                    raise RuntimeError(
                        f"Unmatched token in scene {source['scene_index'] + 1}: {token['text']!r}"
                    )
                selected = phoneme_groups[cursor : cursor + count]
                if len(selected) != count:
                    raise RuntimeError("Phoneme timing coverage ended before source tokens")
                start = scene_offset + selected[0]["start"]
                end = scene_offset + selected[-1]["end"]
                words.append(
                    {
                        "text": token["text"],
                        "normalized": _normalized_token(token["text"]),
                        "source_index": source_index,
                        "scene_index": source["scene_index"],
                        "start": round(start, 6),
                        "end": round(end, 6),
                        "confidence": None,
                    }
                )
                cursor += count
                expected_tokens += 1
            if cursor != len(phoneme_groups):
                raise RuntimeError(
                    f"Scene {source['scene_index'] + 1} left {len(phoneme_groups) - cursor} "
                    "phoneme groups unmatched"
                )
            scene_offset += scene.duration_seconds

        checks = validate_word_timings(words, spec.video.duration_seconds)
        grouped_words = assign_caption_groups(
            words,
            spec.captions.max_words_per_group,
            spec.captions.max_characters_per_group,
        )
        if len(grouped_words) != expected_tokens:
            raise RuntimeError("Caption grouping changed word coverage")
        group_sizes = {
            group_id: [word for word in grouped_words if word["group_index"] == group_id]
            for group_id in {word["group_index"] for word in grouped_words}
        }
        if any(len(group) > spec.captions.max_words_per_group for group in group_sizes.values()):
            raise RuntimeError("Caption group exceeds configured word limit")
        if any(
            len(" ".join(word["text"] for word in group))
            > spec.captions.max_characters_per_group
            for group in group_sizes.values()
        ):
            raise RuntimeError("Caption group exceeds configured character limit")

        payload = {
            "schema_version": "1.0",
            "provider": self.name,
            "provider_version": self.version,
            "language": "pt-BR",
            "granularity": "word",
            "timing_source": "model-predicted phoneme durations projected to source tokens",
            "independent_forced_alignment": False,
            "quality_status": "NOT_DONE",
            "quality_reason": (
                "No human pt-BR gold boundaries were available; monotonicity and lexical "
                "coverage do not prove temporal precision."
            ),
            "checks": {
                **checks,
                "lexical_coverage": 1.0,
                "unmatched_tokens": [],
                "word_count": len(grouped_words),
                "caption_group_count": len(group_sizes),
                "max_words_per_group": max(len(group) for group in group_sizes.values()),
                "max_characters_per_group": max(
                    len(" ".join(word["text"] for word in group))
                    for group in group_sizes.values()
                ),
            },
            "words": grouped_words,
        }
        _atomic_json(words_output, payload)
        _atomic_text(srt_output, _srt(grouped_words, spec.video.duration_seconds))
        _atomic_text(ass_output, _ass(grouped_words, spec.video.duration_seconds))
        return {
            "provider": self.name,
            "language": "pt-BR",
            "granularity": "word",
            "word_count": len(grouped_words),
            "lexical_coverage": 1.0,
            "monotonic": True,
            "independent_forced_alignment": False,
            "quality_status": "NOT_DONE",
        }


class P1BKokoroDurationAlignment:
    name = "kokoro-duration-projection"
    version = "p1b-1"

    def align(
        self,
        spec: P1BSceneSpec | CreativePlan,
        timing_input: Path,
        timeline_input: Path,
        words_output: Path,
        srt_output: Path,
        ass_output: Path,
    ) -> dict:
        timing_payload = json.loads(timing_input.read_text(encoding="utf-8"))
        timeline = json.loads(timeline_input.read_text(encoding="utf-8"))
        if timing_payload.get("timing_kind") != "model_predicted_phoneme_duration":
            raise RuntimeError("Unexpected Kokoro timing artifact")

        words: list[dict] = []
        expected_tokens = 0
        for scene, source, scheduled in zip(
            spec.scenes,
            timing_payload["scenes"],
            timeline["scenes"],
            strict=True,
        ):
            phoneme_groups = _group_phoneme_timings(source["phoneme_timings"])
            if len(phoneme_groups) != source["phoneme_group_count"]:
                raise RuntimeError(
                    f"Scene {source['scene_index'] + 1} timing groups do not match "
                    "the phonemized utterance"
                )
            cursor = 0
            for source_index, token in enumerate(source["source_tokens"]):
                count = token["phoneme_group_count"]
                if count <= 0:
                    raise RuntimeError(
                        f"Unmatched token in scene {source['scene_index'] + 1}: {token['text']!r}"
                    )
                selected = phoneme_groups[cursor : cursor + count]
                if len(selected) != count:
                    raise RuntimeError("Phoneme timing coverage ended before source tokens")
                start = scheduled["speech_start_seconds"] + selected[0]["start"]
                end = scheduled["speech_start_seconds"] + selected[-1]["end"]
                words.append(
                    {
                        "text": token["text"],
                        "normalized": _normalized_token(token["text"]),
                        "source_index": source_index,
                        "scene_index": source["scene_index"],
                        "start": round(start, 6),
                        "end": round(end, 6),
                        "confidence": None,
                    }
                )
                cursor += count
                expected_tokens += 1
            if cursor != len(phoneme_groups):
                raise RuntimeError(
                    f"Scene {source['scene_index'] + 1} left {len(phoneme_groups) - cursor} "
                    "phoneme groups unmatched"
                )

        checks = validate_word_timings(words, timeline["total_seconds"])
        grouped_words = assign_caption_groups(
            words,
            spec.captions.max_words_per_group,
            spec.captions.max_characters_per_group,
        )
        if len(grouped_words) != expected_tokens:
            raise RuntimeError("Caption grouping changed word coverage")
        group_sizes = {
            group_id: [word for word in grouped_words if word["group_index"] == group_id]
            for group_id in {word["group_index"] for word in grouped_words}
        }
        payload = {
            "schema_version": "1.1",
            "provider": self.name,
            "provider_version": self.version,
            "language": "pt-BR",
            "granularity": "word",
            "timing_source": "model-predicted phoneme durations projected onto resolved timeline",
            "independent_forced_alignment": False,
            "quality_status": "NOT_DONE",
            "quality_reason": (
                "No human pt-BR gold boundaries were available; monotonicity and lexical "
                "coverage do not prove temporal precision."
            ),
            "checks": {
                **checks,
                "lexical_coverage": 1.0,
                "unmatched_tokens": [],
                "word_count": len(grouped_words),
                "caption_group_count": len(group_sizes),
                "timeline_offsets_applied": True,
            },
            "words": grouped_words,
        }
        _atomic_json(words_output, payload)
        _atomic_text(srt_output, _srt(grouped_words, timeline["total_seconds"]))
        _atomic_text(ass_output, _ass(grouped_words, timeline["total_seconds"]))
        return {
            "provider": self.name,
            "language": "pt-BR",
            "granularity": "word",
            "word_count": len(grouped_words),
            "lexical_coverage": 1.0,
            "monotonic": True,
            "timeline_offsets_applied": True,
            "independent_forced_alignment": False,
            "quality_status": "NOT_DONE",
        }
