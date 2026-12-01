from __future__ import annotations

import tempfile
from pathlib import Path

from .hashing import sha256_file
from .subprocesses import run_command


def _active_bounds(samples, sample_rate: int) -> tuple[float, float]:
    import numpy as np

    if len(samples) == 0:
        raise RuntimeError("Cannot diagnose empty audio")
    mono = samples if samples.ndim == 1 else samples.mean(axis=1)
    peak = float(np.max(np.abs(mono)))
    if peak <= 0:
        raise RuntimeError("Cannot diagnose silent audio")
    active = np.flatnonzero(np.abs(mono) >= peak * 0.001)
    if len(active) == 0:
        raise RuntimeError("Cannot locate active audio samples")
    return float(active[0] / sample_rate), float(active[-1] / sample_rate)


def diagnose_audio_boundaries(
    raw_scenes: list[Path],
    composed_wav: Path,
    final_video: Path,
    timeline: dict,
) -> dict:
    import soundfile as sf

    composed, composed_rate = sf.read(composed_wav, always_2d=False)
    with tempfile.TemporaryDirectory(prefix="video-factory-audio-qa-") as temp_dir:
        decoded = Path(temp_dir) / "final.wav"
        run_command(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(final_video),
                "-map",
                "0:a:0",
                "-ar",
                str(composed_rate),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(decoded),
            ]
        )
        final_samples, final_rate = sf.read(decoded, always_2d=False)

    if final_rate != composed_rate:
        raise RuntimeError("Decoded final audio sample rate differs from composed WAV")
    scene_reports: list[dict] = []
    tolerance = 0.08
    for path, scheduled in zip(raw_scenes, timeline["scenes"], strict=True):
        raw, raw_rate = sf.read(path, always_2d=False)
        raw_first, raw_last = _active_bounds(raw, raw_rate)
        audio_start_seconds = scheduled.get(
            "audio_start_seconds", scheduled["start_seconds"]
        )
        start_sample = round(audio_start_seconds * composed_rate)
        end_sample = start_sample + round(scheduled["span_seconds"] * composed_rate)
        composed_first, composed_last = _active_bounds(
            composed[start_sample:end_sample], composed_rate
        )
        final_first, final_last = _active_bounds(
            final_samples[start_sample:end_sample], final_rate
        )
        expected_first = (
            scheduled["speech_start_seconds"] - audio_start_seconds + raw_first
        )
        expected_last = (
            scheduled["speech_start_seconds"] - audio_start_seconds + raw_last
        )
        checks = {
            "composed_onset_matches_raw_plus_margin": abs(composed_first - expected_first)
            <= tolerance,
            "final_onset_matches_composed": abs(final_first - composed_first) <= tolerance,
            "composed_end_preserved": composed_last + tolerance >= expected_last,
            "final_end_preserved": final_last + tolerance >= composed_last,
            "leading_guard_present": composed_first >= 0.1,
            "speech_within_scene_span": final_last <= scheduled["span_seconds"] + tolerance,
        }
        scene_reports.append(
            {
                "scene_index": scheduled["scene_index"],
                "raw": {
                    "path": str(path),
                    "sha256": sha256_file(path),
                    "sample_rate": raw_rate,
                    "first_active_seconds": round(raw_first, 6),
                    "last_active_seconds": round(raw_last, 6),
                },
                "composed": {
                    "first_active_seconds_in_scene": round(composed_first, 6),
                    "last_active_seconds_in_scene": round(composed_last, 6),
                },
                "final_mp4": {
                    "first_active_seconds_in_scene": round(final_first, 6),
                    "last_active_seconds_in_scene": round(final_last, 6),
                },
                "expected": {
                    "first_active_seconds_in_scene": round(expected_first, 6),
                    "last_active_seconds_in_scene": round(expected_last, 6),
                },
                "checks": checks,
            }
        )
    checks = {
        "all_scene_boundaries_preserved": all(
            all(scene["checks"].values()) for scene in scene_reports
        ),
        "composed_wav_hash_recorded": True,
        "final_mp4_hash_recorded": True,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "method": (
            "-60 dB relative active-sample boundaries compared across raw Kokoro WAV, "
            "timeline-composed WAV, and decoded final MP4; this proves temporal integrity, "
            "not perceived phoneme quality"
        ),
        "tolerance_seconds": tolerance,
        "composed_wav": {"path": str(composed_wav), "sha256": sha256_file(composed_wav)},
        "final_mp4": {"path": str(final_video), "sha256": sha256_file(final_video)},
        "checks": checks,
        "scenes": scene_reports,
        "perceptual_quality": "NOT_DONE",
    }
