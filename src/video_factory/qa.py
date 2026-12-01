from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

from .hashing import sha256_file
from .subprocesses import run_command


def probe(path: Path) -> dict:
    result = run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=format_name,duration,size:stream=index,codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,pix_fmt,sample_rate,channels,duration:stream_tags=language",
            "-of",
            "json",
            str(path),
        ]
    )
    return json.loads(result.stdout)


def validate_media(
    path: Path,
    qa_dir: Path,
    *,
    expected_duration: float | None = None,
    sample_seconds: list[float] | None = None,
) -> tuple[dict, list[Path]]:
    data = probe(path)
    streams = data.get("streams", [])
    video = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    subtitles = [stream for stream in streams if stream.get("codec_type") == "subtitle"]
    duration = float(data["format"]["duration"])
    checks = {
        "video_stream_exactly_one": len(video) == 1,
        "audio_stream_present": len(audio) >= 1,
        "subtitle_stream_present": len(subtitles) >= 1,
        "dimensions_1080x1920": bool(video) and video[0].get("width") == 1080 and video[0].get("height") == 1920,
        "fps_30": bool(video)
        and Fraction(video[0].get("r_frame_rate", "0/1")) == 30
        and Fraction(video[0].get("avg_frame_rate", "0/1")) == 30,
        "video_h264": bool(video) and video[0].get("codec_name") == "h264",
        "pixel_format_yuv420p": bool(video) and video[0].get("pix_fmt") == "yuv420p",
        "audio_aac": bool(audio) and audio[0].get("codec_name") == "aac",
        "subtitle_mov_text": bool(subtitles) and subtitles[0].get("codec_name") == "mov_text",
    }
    if expected_duration is None:
        checks["duration_20_to_40"] = 20 <= duration <= 40
    else:
        checks["duration_matches_timeline"] = abs(duration - expected_duration) <= 0.15
    run_command(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-f",
            "null",
            "-",
        ]
    )
    checks["full_decode"] = True
    qa_dir.mkdir(parents=True, exist_ok=True)
    frames: list[Path] = []
    selected_seconds = sample_seconds or [4.0, 12.0, 20.0]
    for second in selected_seconds:
        if sample_seconds is None:
            label = f"{round(second):02d}"
        else:
            label = f"{round(second * 1000):06d}ms"
        frame = qa_dir / f"frame-{label}.png"
        temporary = qa_dir / f".frame-{label}.tmp.png"
        run_command(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-ss",
                str(second),
                "-i",
                str(path),
                "-frames:v",
                "1",
                str(temporary),
            ]
        )
        temporary.replace(frame)
        frames.append(frame)
    report = {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "probe": data,
        "sha256": sha256_file(path),
        "sample_frames": [{"path": str(frame), "sha256": sha256_file(frame)} for frame in frames],
        "visual_review": "PENDING_MANUAL_REVIEW",
        "audio_review": "PENDING_LISTENING_REVIEW",
    }
    if report["status"] != "PASS":
        failures = [name for name, passed in checks.items() if not passed]
        raise RuntimeError(f"Audiovisual QA failed: {', '.join(failures)}")
    return report, frames
