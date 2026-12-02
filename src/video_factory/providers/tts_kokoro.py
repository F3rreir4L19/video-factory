from __future__ import annotations

import importlib.metadata
import json
import re
import resource
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from video_factory.hashing import sha256_file
from video_factory.models import CreativePlan, P1ASceneSpec, P1BSceneSpec
from video_factory.narration import KOKORO_CAPABILITIES, resolve_kokoro_direction
from video_factory.subprocesses import run_command


KOKORO_MODEL_SHA256 = "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a"
KOKORO_VOICES_SHA256 = "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"


def _load_deterministic_kokoro(model: Path, voices: Path):
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    ort.set_seed(0)
    options = ort.SessionOptions()
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.add_session_config_entry("session.use_deterministic_compute", "1")
    session = ort.InferenceSession(
        str(model),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    kokoro = Kokoro.__new__(Kokoro)
    kokoro._setup(
        session=session,
        model_path=str(model),
        voices_path=str(voices),
        espeak_config=None,
        vocab_config=None,
    )
    return kokoro


def _atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


class KokoroOnnxTTS:
    name = "kokoro-onnx"
    version = "0.6.1-provider-v2"
    p1b_version = "0.6.1-provider-p1b-v4-location-independent"
    capabilities = KOKORO_CAPABILITIES
    loudness_filter = "loudnorm=I=-20:LRA=7:TP=-2"

    def __init__(self, model: Path, voices: Path, ffmpeg: str = "ffmpeg"):
        self.model = model
        self.voices = voices
        self.ffmpeg = ffmpeg
        self._require_artifact(self.model, KOKORO_MODEL_SHA256)
        self._require_artifact(self.voices, KOKORO_VOICES_SHA256)

    @staticmethod
    def _require_artifact(path: Path, expected_sha256: str) -> None:
        if not path.is_file():
            raise RuntimeError(
                f"Missing local Kokoro artifact: {path}. Run scripts/setup-kokoro.sh first."
            )
        actual = sha256_file(path)
        if actual != expected_sha256:
            raise RuntimeError(
                f"Kokoro artifact checksum mismatch for {path}: expected "
                f"{expected_sha256}, got {actual}"
            )

    def synthesize(
        self,
        spec: P1ASceneSpec,
        output: Path,
        scenes_dir: Path,
        timing_output: Path,
    ) -> dict:
        try:
            import soundfile as sf
        except ImportError as error:
            raise RuntimeError(
                "Kokoro dependencies are not installed; run "
                ".venv/bin/pip install -e '.[p1a]'"
            ) from error

        started = time.monotonic()
        load_started = time.monotonic()
        kokoro = _load_deterministic_kokoro(self.model, self.voices)
        model_load_seconds = time.monotonic() - load_started
        if not kokoro.has_timings:
            raise RuntimeError("The configured Kokoro export has no duration output")

        output.parent.mkdir(parents=True, exist_ok=True)
        scenes_dir.mkdir(parents=True, exist_ok=True)
        scene_paths: list[Path] = []
        timing_scenes: list[dict] = []

        with tempfile.TemporaryDirectory(prefix="video-factory-kokoro-") as temp_dir:
            temp = Path(temp_dir)
            for index, scene in enumerate(spec.scenes):
                scene_started = time.monotonic()
                samples, sample_rate, timings = kokoro.create_timed(
                    scene.narration,
                    voice=spec.voice.preset,
                    speed=spec.voice.speed,
                    lang="pt-br",
                )
                inference_seconds = time.monotonic() - scene_started
                raw_duration = len(samples) / sample_rate
                if raw_duration >= scene.duration_seconds:
                    raise RuntimeError(
                        f"Scene {index + 1} narration is {raw_duration:.3f}s but its "
                        f"slot is {scene.duration_seconds}s; refusing to truncate speech"
                    )

                raw_path = temp / f"scene-{index + 1:02d}-raw.wav"
                sf.write(raw_path, samples, sample_rate, subtype="PCM_16")
                scene_path = scenes_dir / f"scene-{index + 1:02d}.wav"
                temporary_scene = scene_path.with_name(f".{scene_path.stem}.tmp.wav")
                run_command(
                    [
                        self.ffmpeg,
                        "-v",
                        "error",
                        "-y",
                        "-i",
                        str(raw_path),
                        "-af",
                        f"apad,atrim=duration={scene.duration_seconds}",
                        "-ar",
                        "48000",
                        "-ac",
                        "1",
                        str(temporary_scene),
                    ]
                )
                temporary_scene.replace(scene_path)
                scene_paths.append(scene_path)

                source_tokens = re.findall(r"\S+", scene.narration)
                phonemes = kokoro.tokenizer.phonemize(scene.narration, "pt-br")
                token_group_counts = [
                    len(kokoro.tokenizer.phonemize(token, "pt-br").split())
                    for token in source_tokens
                ]
                phoneme_group_count = len(phonemes.split())
                if sum(token_group_counts) != phoneme_group_count:
                    raise RuntimeError(
                        f"Scene {index + 1} source-to-phoneme segmentation is not exact: "
                        f"{sum(token_group_counts)} token groups vs {phoneme_group_count} "
                        "utterance groups"
                    )
                timing_scenes.append(
                    {
                        "scene_index": index,
                        "text": scene.narration,
                        "slot_duration_seconds": scene.duration_seconds,
                        "raw_duration_seconds": round(raw_duration, 6),
                        "inference_seconds": round(inference_seconds, 6),
                        "rtf": round(inference_seconds / raw_duration, 6),
                        "sample_rate": sample_rate,
                        "phonemes": phonemes,
                        "phoneme_group_count": phoneme_group_count,
                        "source_tokens": [
                            {"text": token, "phoneme_group_count": group_count}
                            for token, group_count in zip(source_tokens, token_group_counts)
                        ],
                        "phoneme_timings": [asdict(timing) for timing in timings],
                    }
                )

            temporary_output = output.with_suffix(".tmp.wav")
            command = [self.ffmpeg, "-v", "error", "-y"]
            for path in scene_paths:
                command.extend(["-i", str(path)])
            inputs = "".join(f"[{index}:a]" for index in range(len(scene_paths)))
            command.extend(
                [
                    "-filter_complex",
                    (
                        f"{inputs}concat=n={len(scene_paths)}:v=0:a=1[joined];"
                        f"[joined]{self.loudness_filter}[out]"
                    ),
                    "-map",
                    "[out]",
                    "-ar",
                    "48000",
                    "-ac",
                    "1",
                    str(temporary_output),
                ]
            )
            run_command(command)
            temporary_output.replace(output)

        timing_payload = {
            "schema_version": "1.0",
            "provider": self.name,
            "provider_version": importlib.metadata.version("kokoro-onnx"),
            "model_sha256": KOKORO_MODEL_SHA256,
            "voices_sha256": KOKORO_VOICES_SHA256,
            "voice": spec.voice.preset,
            "language": "pt-BR",
            "timing_kind": "model_predicted_phoneme_duration",
            "independent_forced_alignment": False,
            "scenes": timing_scenes,
        }
        _atomic_json(timing_output, timing_payload)
        return {
            "provider": self.name,
            "provider_version": importlib.metadata.version("kokoro-onnx"),
            "voice": spec.voice.preset,
            "language": "pt-BR",
            "generated_locally": True,
            "model_load_seconds": round(model_load_seconds, 6),
            "elapsed_seconds_provider": round(time.monotonic() - started, 6),
            "scene_rtf": [scene["rtf"] for scene in timing_scenes],
            "peak_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "alignment_granularity": "phoneme-predicted",
            "model_sha256": KOKORO_MODEL_SHA256,
            "voices_sha256": KOKORO_VOICES_SHA256,
            "loudness_filter": self.loudness_filter,
        }

    def synthesize_p1b(
        self,
        spec: P1BSceneSpec | CreativePlan,
        scenes_dir: Path,
        timing_output: Path,
        direction_output: Path,
    ) -> dict:
        try:
            import numpy as np
            import soundfile as sf
        except ImportError as error:
            raise RuntimeError(
                "Kokoro dependencies are not installed; run "
                ".venv/bin/pip install -e '.[p1a]'"
            ) from error

        started = time.monotonic()
        load_started = time.monotonic()
        kokoro = _load_deterministic_kokoro(self.model, self.voices)
        model_load_seconds = time.monotonic() - load_started
        if not kokoro.has_timings:
            raise RuntimeError("The configured Kokoro export has no duration output")

        scenes_dir.mkdir(parents=True, exist_ok=True)
        timing_scenes: list[dict] = []
        directions: list[dict] = []
        inference_metrics: list[dict] = []
        for index, scene in enumerate(spec.scenes):
            direction = scene.narration_direction or spec.video.narration_direction
            resolved = resolve_kokoro_direction(direction, spec.voice.speed)
            scene_started = time.monotonic()
            samples, sample_rate, timings = kokoro.create_timed(
                scene.narration,
                voice=spec.voice.preset,
                speed=resolved["effective_speed"],
                lang="pt-br",
            )
            inference_seconds = time.monotonic() - scene_started
            if sample_rate <= 0 or len(samples) == 0:
                raise RuntimeError(f"Kokoro returned empty audio for scene {index + 1}")
            raw_duration = len(samples) / sample_rate
            scene_path = scenes_dir / f"scene-{index + 1:02d}-raw.wav"
            temporary = scene_path.with_name(f".{scene_path.stem}.tmp.wav")
            sf.write(temporary, samples, sample_rate, subtype="PCM_16")
            temporary.replace(scene_path)

            peak = float(np.max(np.abs(samples)))
            threshold = peak * 0.001
            active = np.flatnonzero(np.abs(samples) >= threshold)
            first_active = int(active[0]) if len(active) else 0
            last_active = int(active[-1]) if len(active) else len(samples) - 1

            source_tokens = re.findall(r"\S+", scene.narration)
            phonemes = kokoro.tokenizer.phonemize(scene.narration, "pt-br")
            token_group_counts = [
                len(kokoro.tokenizer.phonemize(token, "pt-br").split())
                for token in source_tokens
            ]
            phoneme_group_count = len(phonemes.split())
            if sum(token_group_counts) != phoneme_group_count:
                raise RuntimeError(
                    f"Scene {index + 1} source-to-phoneme segmentation is not exact: "
                    f"{sum(token_group_counts)} token groups vs {phoneme_group_count} "
                    "utterance groups"
                )
            timing_scenes.append(
                {
                    "scene_index": index,
                    "text": scene.narration,
                    "raw_audio": scene_path.name,
                    "raw_audio_sha256": sha256_file(scene_path),
                    "raw_duration_seconds": round(raw_duration, 6),
                    "sample_rate": sample_rate,
                    "first_active_seconds": round(first_active / sample_rate, 6),
                    "last_active_seconds": round(last_active / sample_rate, 6),
                    "phonemes": phonemes,
                    "phoneme_group_count": phoneme_group_count,
                    "source_tokens": [
                        {"text": token, "phoneme_group_count": group_count}
                        for token, group_count in zip(source_tokens, token_group_counts)
                    ],
                    "phoneme_timings": [asdict(timing) for timing in timings],
                }
            )
            inference_metrics.append(
                {
                    "scene_index": index,
                    "inference_seconds": round(inference_seconds, 6),
                    "rtf": round(inference_seconds / raw_duration, 6),
                }
            )
            directions.append({"scene_index": index, **resolved})

        timing_payload = {
            "schema_version": "1.1",
            "provider": self.name,
            "provider_version": importlib.metadata.version("kokoro-onnx"),
            "provider_adapter_version": self.p1b_version,
            "model_sha256": KOKORO_MODEL_SHA256,
            "voices_sha256": KOKORO_VOICES_SHA256,
            "voice": spec.voice.preset,
            "language": "pt-BR",
            "timing_kind": "model_predicted_phoneme_duration",
            "independent_forced_alignment": False,
            "scenes": timing_scenes,
        }
        _atomic_json(timing_output, timing_payload)
        _atomic_json(
            direction_output,
            {
                "schema_version": "1.0",
                "provider": self.name,
                "capabilities": self.capabilities.as_dict(),
                "scenes": directions,
            },
        )
        return {
            "provider": self.name,
            "provider_version": importlib.metadata.version("kokoro-onnx"),
            "provider_adapter_version": self.p1b_version,
            "generated_locally": True,
            "scene_count": len(timing_scenes),
            "model_load_seconds": round(model_load_seconds, 6),
            "elapsed_seconds_provider": round(time.monotonic() - started, 6),
            "capabilities": self.capabilities.as_dict(),
            "no_trimming": True,
            "deterministic_compute": True,
            "execution_provider": "CPUExecutionProvider",
            "intra_op_num_threads": 1,
            "inter_op_num_threads": 1,
            "scene_inference_metrics": inference_metrics,
        }
