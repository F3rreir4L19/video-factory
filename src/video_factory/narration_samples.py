from __future__ import annotations

import importlib.metadata
import json
import time
from pathlib import Path

from .hashing import sha256_file
from .models import NarrativeIntent, NarrationDirection, NarrationProfile
from .narration import resolve_kokoro_direction
from .pipeline import atomic_json
from .providers.tts_kokoro import KokoroOnnxTTS


def generate_narration_samples(
    project_root: Path,
    text_file: Path | None = None,
) -> dict:
    try:
        import soundfile as sf
        from kokoro_onnx import Kokoro
    except ImportError as error:
        raise RuntimeError(
            "Kokoro dependencies are not installed; run .venv/bin/pip install -e '.[p1a]'"
        ) from error

    root = project_root.resolve()
    source = text_file or root / "fixtures" / "p1b-narration-sample-pt-BR.txt"
    text = source.read_text(encoding="utf-8").strip()
    if not text:
        raise RuntimeError("Narration sample text is empty")
    model = root / ".local-tools" / "kokoro" / "kokoro-v1.0.onnx"
    voices = root / ".local-tools" / "kokoro" / "voices-v1.0.bin"
    provider = KokoroOnnxTTS(model=model, voices=voices)
    kokoro = Kokoro(str(model), str(voices))
    output_dir = root / "build" / "p1b" / "narration-samples"
    output_dir.mkdir(parents=True, exist_ok=True)
    samples: list[dict] = []
    for profile in NarrationProfile:
        direction = NarrationDirection(
            profile=profile,
            desired_speed=None,
            pause_before_seconds=0.0,
            pause_after_seconds=0.0,
            emphases=[],
            intensity=0.5,
            intent=NarrativeIntent.NEUTRAL,
        )
        resolved = resolve_kokoro_direction(direction, 1.0)
        started = time.monotonic()
        waveform, sample_rate, _ = kokoro.create_timed(
            text,
            voice="pf_dora",
            speed=resolved["effective_speed"],
            lang="pt-br",
        )
        path = output_dir / f"{profile.value}.wav"
        temporary = path.with_name(f".{path.stem}.tmp.wav")
        sf.write(temporary, waveform, sample_rate, subtype="PCM_16")
        temporary.replace(path)
        samples.append(
            {
                "profile": profile.value,
                "path": str(path),
                "sha256": sha256_file(path),
                "duration_seconds": round(len(waveform) / sample_rate, 6),
                "sample_rate": sample_rate,
                "elapsed_seconds": round(time.monotonic() - started, 6),
                "direction": resolved,
            }
        )
    manifest = output_dir / "manifest.json"
    atomic_json(
        manifest,
        {
            "schema_version": "1.0",
            "provider": provider.name,
            "provider_version": importlib.metadata.version("kokoro-onnx"),
            "voice": "pf_dora",
            "language": "pt-BR",
            "text": text,
            "source": str(source),
            "samples": samples,
            "technical_status": "PASS",
            "naturalness_status": "NOT_DONE",
            "naturalness_reason": "Profile preference requires blind human listening review.",
        },
    )
    return {
        "status": "PASS",
        "quality_status": "NOT_DONE",
        "manifest": str(manifest),
        "samples": samples,
    }

