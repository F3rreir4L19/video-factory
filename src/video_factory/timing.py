from __future__ import annotations

import math
from copy import deepcopy

from .models import CreativePlan, EasingPreset, P1BSceneSpec, TimingMode, TransitionType
from .narration import PROFILE_NARRATIVE_PAUSES


TIMELINE_VERSION = "p1b-timeline-v1"


def _ceil_frames(seconds: float, fps: int) -> int:
    return math.ceil(seconds * fps - 1e-9)


def _round_frames(seconds: float, fps: int) -> int:
    return round(seconds * fps)


def _seconds(frames: int, fps: int) -> float:
    return round(frames / fps, 6)


def resolve_timeline(spec: P1BSceneSpec | CreativePlan, timing_payload: dict) -> dict:
    fps = spec.video.fps
    policy = spec.video.timing
    sources = timing_payload.get("scenes", [])
    if len(sources) != len(spec.scenes):
        raise RuntimeError("Kokoro timing scene count does not match SceneSpec")

    scenes: list[dict] = []
    cursor = 0
    for index, (scene, source) in enumerate(zip(spec.scenes, sources, strict=True)):
        direction = scene.narration_direction or spec.video.narration_direction
        transition = scene.transition or spec.video.default_transition
        if index == len(spec.scenes) - 1:
            transition_type = TransitionType.CUT
            transition_frames = 0
            transition_easing = EasingPreset.LINEAR
        else:
            transition_type = transition.type
            transition_frames = _round_frames(transition.duration_seconds, fps)
            transition_easing = transition.easing

        narrative_before = 0.0
        narrative_after = 0.0
        if policy.mode == TimingMode.NARRATIVE:
            narrative_before, narrative_after = PROFILE_NARRATIVE_PAUSES[direction.profile]

        leading_frames = _ceil_frames(
            policy.leading_safety_seconds
            + direction.pause_before_seconds
            + narrative_before,
            fps,
        )
        trailing_frames = _ceil_frames(
            policy.trailing_safety_seconds
            + direction.pause_after_seconds
            + narrative_after,
            fps,
        )
        speech_frames = _ceil_frames(float(source["raw_duration_seconds"]), fps)
        required_span_frames = leading_frames + speech_frames + trailing_frames

        if policy.mode == TimingMode.MANUAL:
            assert scene.duration_seconds is not None
            duration_frames = _round_frames(scene.duration_seconds, fps)
            span_frames = duration_frames - transition_frames
            if required_span_frames > span_frames:
                raise RuntimeError(
                    f"Scene {index + 1} needs {required_span_frames} frames for narration "
                    f"and safety but manual timing provides {span_frames} frames"
                )
        else:
            min_frames = _ceil_frames(policy.min_scene_duration_seconds, fps)
            max_frames = _round_frames(policy.max_scene_duration_seconds, fps)
            span_frames = max(required_span_frames, min_frames)
            if span_frames > max_frames:
                raise RuntimeError(
                    f"Scene {index + 1} needs {span_frames} frames, exceeding configured "
                    f"maximum {max_frames}; refusing to cut speech"
                )
            duration_frames = span_frames + transition_frames

        speech_start = cursor + leading_frames
        speech_end = speech_start + speech_frames
        scenes.append(
            {
                "scene_index": index,
                "start_frame": cursor,
                "start_seconds": _seconds(cursor, fps),
                "duration_frames": duration_frames,
                "duration_seconds": _seconds(duration_frames, fps),
                "span_frames": span_frames,
                "span_seconds": _seconds(span_frames, fps),
                "end_frame": cursor + duration_frames,
                "end_seconds": _seconds(cursor + duration_frames, fps),
                "speech_start_frame": speech_start,
                "speech_start_seconds": _seconds(speech_start, fps),
                "speech_end_frame": speech_end,
                "speech_end_seconds": _seconds(speech_end, fps),
                "raw_audio_duration_seconds": source["raw_duration_seconds"],
                "leading_safety_frames": leading_frames,
                "trailing_safety_frames": span_frames - leading_frames - speech_frames,
                "transition": {
                    "type": transition_type.value,
                    "duration_frames": transition_frames,
                    "duration_seconds": _seconds(transition_frames, fps),
                    "easing": transition_easing.value,
                },
            }
        )
        cursor += span_frames

    for current, following in zip(scenes, scenes[1:]):
        overlap = current["transition"]["duration_frames"]
        if overlap >= current["duration_frames"] or overlap >= following["duration_frames"]:
            raise RuntimeError("Transition overlap must be shorter than both adjacent scenes")
        if current["end_frame"] - overlap != following["start_frame"]:
            raise RuntimeError("Timeline transition geometry is inconsistent")

    return {
        "schema_version": "1.0",
        "timeline_version": TIMELINE_VERSION,
        "mode": policy.mode.value,
        "fps": fps,
        "total_frames": cursor,
        "total_seconds": _seconds(cursor, fps),
        "scenes": scenes,
        "checks": {
            "speech_not_truncated": True,
            "safety_margins_preserved": True,
            "transition_overlaps_consistent": True,
            "frame_quantized": True,
        },
    }


def retime_visual_cues(timeline: dict, offset_seconds: float | None) -> dict:
    """Move only visual scene cues; positive means visual-first, negative audio-first."""
    result = deepcopy(timeline)
    fps = int(result["fps"])
    original_total = int(result["total_frames"])
    scenes = result["scenes"]
    for scene in scenes:
        scene["audio_start_frame"] = scene["start_frame"]
        scene["audio_start_seconds"] = scene["start_seconds"]

    if offset_seconds is None:
        actual_offsets = [
            (scene["speech_start_frame"] - scene["start_frame"]) / fps
            for scene in scenes
        ]
        result["av_sync"] = {
            "strategy": "baseline",
            "configured_offset_seconds": None,
            "actual_offsets_seconds": [round(value, 6) for value in actual_offsets],
            "positive_means_visual_first": True,
        }
        return result

    offset_frames = round(offset_seconds * fps)
    starts = [scene["speech_start_frame"] - offset_frames for scene in scenes]
    if any(start < 0 for start in starts):
        raise RuntimeError("Requested visual-first offset would place a scene before frame zero")
    if any(following <= current for current, following in zip(starts, starts[1:])):
        raise RuntimeError("Retimed visual scene starts must remain strictly increasing")

    original_last_duration = int(scenes[-1]["duration_frames"])
    for index, (scene, start) in enumerate(zip(scenes, starts, strict=True)):
        scene["start_frame"] = start
        scene["start_seconds"] = _seconds(start, fps)
        if index + 1 < len(scenes):
            duration = (
                starts[index + 1]
                - start
                + int(scene["transition"]["duration_frames"])
            )
        else:
            duration = original_last_duration
        if duration <= int(scene["transition"]["duration_frames"]):
            raise RuntimeError("Retimed visual duration cannot fit its transition")
        scene["duration_frames"] = duration
        scene["duration_seconds"] = _seconds(duration, fps)
        scene["end_frame"] = start + duration
        scene["end_seconds"] = _seconds(start + duration, fps)

    for current, following in zip(scenes, scenes[1:]):
        overlap = int(current["transition"]["duration_frames"])
        if current["end_frame"] - overlap != following["start_frame"]:
            raise RuntimeError("Retimed visual transition geometry is inconsistent")
    if any(
        current["speech_end_frame"] > following["speech_start_frame"]
        for current, following in zip(scenes, scenes[1:])
    ):
        raise RuntimeError("Audio-first experiment would overlap adjacent narrations")

    total_frames = max(original_total, int(scenes[-1]["end_frame"]))
    result["total_frames"] = total_frames
    result["total_seconds"] = _seconds(total_frames, fps)
    result["av_sync"] = {
        "strategy": "visual_first" if offset_seconds > 0 else "audio_first",
        "configured_offset_seconds": offset_seconds,
        "configured_offset_frames": offset_frames,
        "actual_offsets_seconds": [
            round((scene["speech_start_frame"] - scene["start_frame"]) / fps, 6)
            for scene in scenes
        ],
        "positive_means_visual_first": True,
    }
    result["checks"] = {
        **result["checks"],
        "retimed_visual_geometry_consistent": True,
        "adjacent_speech_non_overlapping": True,
    }
    return result
