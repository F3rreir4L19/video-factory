from __future__ import annotations

import importlib.metadata
import json
import resource
import shutil
import time
from pathlib import Path

from .hashing import sha256_file
from .providers.tts_kokoro import KokoroOnnxTTS
from .subprocesses import run_command


def _atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _audio_details(path: Path) -> dict:
    import soundfile as sf

    info = sf.info(path)
    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "duration_seconds": round(info.duration, 6),
        "sample_rate": info.samplerate,
        "channels": info.channels,
        "subtype": info.subtype,
    }


def generate_tts_comparison(project_root: Path, text_file: Path | None = None) -> dict:
    try:
        import soundfile as sf
        from kokoro_onnx import Kokoro
    except ImportError as error:
        raise RuntimeError(
            "P1-A dependencies are not installed; run .venv/bin/pip install -e '.[p1a]'"
        ) from error

    root = project_root.resolve()
    selected_text = text_file or root / "fixtures" / "tts-comparison-pt-BR.txt"
    text = selected_text.read_text(encoding="utf-8").strip()
    output_dir = root / "build" / "p1a" / "audio-comparison"
    output_dir.mkdir(parents=True, exist_ok=True)

    model = root / ".local-tools" / "kokoro" / "kokoro-v1.0.onnx"
    voices = root / ".local-tools" / "kokoro" / "voices-v1.0.bin"
    KokoroOnnxTTS(model, voices)
    load_started = time.monotonic()
    kokoro = Kokoro(str(model), str(voices))
    model_load_seconds = time.monotonic() - load_started

    samples: list[dict] = []
    for voice in ("pf_dora", "pm_alex", "pm_santa"):
        started = time.monotonic()
        audio, sample_rate = kokoro.create(
            text,
            voice=voice,
            speed=1.0,
            lang="pt-br",
        )
        wall_seconds = time.monotonic() - started
        output = output_dir / f"kokoro-{voice}.wav"
        temporary = output.with_name(f".{output.stem}.tmp.wav")
        sf.write(temporary, audio, sample_rate, subtype="PCM_16")
        temporary.replace(output)
        details = _audio_details(output)
        samples.append(
            {
                **details,
                "provider": "kokoro-onnx",
                "provider_version": importlib.metadata.version("kokoro-onnx"),
                "voice": voice,
                "wall_seconds": round(wall_seconds, 6),
                "rtf": round(wall_seconds / details["duration_seconds"], 6),
            }
        )

    local_espeak = root / ".local-tools" / "usr" / "bin" / "espeak-ng"
    executable = str(local_espeak) if local_espeak.is_file() else shutil.which("espeak-ng")
    if executable is None:
        raise RuntimeError("eSpeak NG fallback is unavailable")
    espeak_output = output_dir / "espeak-ng-pt-br-default.wav"
    temporary_espeak = espeak_output.with_name(f".{espeak_output.stem}.tmp.wav")
    started = time.monotonic()
    run_command(
        [
            executable,
            "-v",
            "pt-br",
            "-s",
            "145",
            "-w",
            str(temporary_espeak),
            text,
        ]
    )
    espeak_wall = time.monotonic() - started
    temporary_espeak.replace(espeak_output)
    espeak_details = _audio_details(espeak_output)
    samples.append(
        {
            **espeak_details,
            "provider": "espeak-ng",
            "provider_version": run_command([executable, "--version"]).stdout.splitlines()[0],
            "voice": "pt-br-default",
            "wall_seconds": round(espeak_wall, 6),
            "rtf": round(espeak_wall / espeak_details["duration_seconds"], 6),
        }
    )

    manifest = {
        "status": "PASS",
        "selection_status": "NOT_DONE",
        "selection_reason": "Human listening is required; generation success is not a quality decision.",
        "text": text,
        "text_sha256": sha256_file(selected_text),
        "model_load_seconds": round(model_load_seconds, 6),
        "peak_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "samples": samples,
        "review_dimensions": [
            "naturalidade",
            "sotaque pt-BR",
            "números e moeda",
            "siglas",
            "nomes próprios",
            "pausas e pergunta",
            "artefatos ou cortes",
        ],
    }
    manifest_path = output_dir / "manifest.json"
    _atomic_json(manifest_path, manifest)
    return {**manifest, "manifest": str(manifest_path)}
