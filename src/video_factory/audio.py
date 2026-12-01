from __future__ import annotations

from pathlib import Path

from .hashing import sha256_file
from .subprocesses import run_command


COMPOSITOR_VERSION = "p1b-audio-compositor-v1"


def compose_timeline_audio(
    scene_paths: list[Path],
    timeline: dict,
    output: Path,
    *,
    ffmpeg: str = "ffmpeg",
    sample_rate: int = 48_000,
) -> dict:
    if len(scene_paths) != len(timeline["scenes"]):
        raise RuntimeError("Audio scene count does not match timeline")
    fps = int(timeline["fps"])
    if sample_rate % fps:
        raise RuntimeError("Audio sample rate must be exactly divisible by video fps")
    samples_per_frame = sample_rate // fps

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.stem}.tmp{output.suffix}")
    temporary.unlink(missing_ok=True)
    command = [ffmpeg, "-v", "error", "-y"]
    for path in scene_paths:
        command.extend(["-i", str(path)])
    filters: list[str] = []
    labels: list[str] = []
    for index, scene in enumerate(timeline["scenes"]):
        delay_samples = scene["leading_safety_frames"] * samples_per_frame
        span_samples = scene["span_frames"] * samples_per_frame
        label = f"scene{index}"
        filters.append(
            f"[{index}:a]aresample={sample_rate},aformat=sample_fmts=s16:"
            f"channel_layouts=mono,adelay={delay_samples}S:all=1,apad,"
            f"atrim=end_sample={span_samples},asetpts=PTS-STARTPTS[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append(
        f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1[joined];"
        "[joined]loudnorm=I=-20:LRA=7:TP=-2[out]"
    )
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(temporary),
        ]
    )
    run_command(command)
    temporary.replace(output)
    return {
        "version": COMPOSITOR_VERSION,
        "scene_count": len(scene_paths),
        "sample_rate": sample_rate,
        "samples_per_frame": samples_per_frame,
        "duration_seconds": timeline["total_seconds"],
        "sha256": sha256_file(output),
        "filters": ["adelay", "apad", "atrim-after-validated-speech", "concat", "loudnorm"],
        "speech_crossfade": False,
    }
