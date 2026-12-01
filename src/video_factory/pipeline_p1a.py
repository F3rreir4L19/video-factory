from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import ValidationError

from .hashing import sha256_file, source_tree_hash, stable_hash
from .models import P1ASceneSpec
from .pipeline import Pipeline, SimulatedInterruption, atomic_json
from .providers.alignment_kokoro import KokoroDurationAlignment
from .providers.renderer_remotion import RemotionRenderer
from .providers.tts_kokoro import KokoroOnnxTTS
from .subprocesses import run_command


P1A_PIPELINE_VERSION = "p1a-v1"
P1A_STEPS = ("validate", "tts", "align", "props", "render", "mux", "qa")


class P1APipeline(Pipeline):
    def __init__(self, project_root: Path, fixture: Path, fail_after: str | None = None):
        super().__init__(
            project_root,
            fixture,
            fail_after=fail_after,
            run_prefix="p1a",
        )

    def run(self) -> dict:
        self.state.begin_run(self.run_id, self.input_hash)
        self.logger.emit(
            "run_started",
            fixture=str(self.fixture),
            input_hash=self.input_hash,
            pipeline_version=P1A_PIPELINE_VERSION,
            pid=os.getpid(),
        )
        try:
            raw = json.loads(self.fixture.read_text(encoding="utf-8"))
            try:
                spec = P1ASceneSpec.model_validate(raw)
            except ValidationError as error:
                raise RuntimeError(f"Invalid P1ASceneSpec: {error}") from error

            p1a_build = self.build / "p1a"
            validated_spec = p1a_build / "spec" / "validated.json"
            validate_key = stable_hash(
                {
                    "version": P1A_PIPELINE_VERSION,
                    "input": self.input_hash,
                    "model_source": source_tree_hash(
                        self.root,
                        ("src/video_factory/models.py",),
                    ),
                }
            )
            self._step(
                "validate",
                validate_key,
                [validated_spec],
                lambda: self._write_validated(validated_spec, spec),
            )

            audio = self.root / "renderer" / "public" / "generated" / "p1a-narration.wav"
            scenes_dir = p1a_build / "audio" / "scenes"
            scene_audio = [scenes_dir / f"scene-{index:02d}.wav" for index in range(1, 4)]
            raw_timings = p1a_build / "alignment" / "kokoro-phoneme-timings.json"
            model = self.root / ".local-tools" / "kokoro" / "kokoro-v1.0.onnx"
            voices = self.root / ".local-tools" / "kokoro" / "voices-v1.0.bin"
            tts_provider = KokoroOnnxTTS(model=model, voices=voices)
            tts_key = stable_hash(
                {
                    "version": tts_provider.version,
                    "voice": spec.voice.model_dump(mode="json"),
                    "texts": [scene.narration for scene in spec.scenes],
                    "durations": [scene.duration_seconds for scene in spec.scenes],
                    "model": sha256_file(model),
                    "voices": sha256_file(voices),
                    "provider_source": source_tree_hash(
                        self.root,
                        ("src/video_factory/providers/tts_kokoro.py",),
                    ),
                }
            )
            self._step(
                "tts",
                tts_key,
                [audio, *scene_audio, raw_timings],
                lambda: tts_provider.synthesize(spec, audio, scenes_dir, raw_timings),
                ("validate",),
            )

            words = p1a_build / "captions" / "words.pt-BR.json"
            captions = p1a_build / "captions" / "captions.pt-BR.srt"
            captions_ass = p1a_build / "captions" / "captions.pt-BR.ass"
            align_provider = KokoroDurationAlignment()
            align_key = stable_hash(
                {
                    "version": align_provider.version,
                    "audio": sha256_file(audio),
                    "timings": sha256_file(raw_timings),
                    "captions": spec.captions.model_dump(mode="json"),
                    "provider_source": source_tree_hash(
                        self.root,
                        ("src/video_factory/providers/alignment_kokoro.py",),
                    ),
                }
            )
            self._step(
                "align",
                align_key,
                [words, captions, captions_ass],
                lambda: align_provider.align(
                    spec,
                    raw_timings,
                    words,
                    captions,
                    captions_ass,
                ),
                ("tts",),
            )

            props = p1a_build / "spec" / "render-props.json"
            props_key = stable_hash(
                {
                    "version": "p1a-render-props-v1",
                    "validated": sha256_file(validated_spec),
                    "words": sha256_file(words),
                }
            )
            self._step(
                "props",
                props_key,
                [props],
                lambda: self._compose_props(spec, words, props),
                ("validate", "align"),
            )

            base_video = p1a_build / "video" / "p1a-base.mp4"
            renderer = RemotionRenderer(self.root)
            renderer_key = stable_hash(
                {
                    "version": renderer.version,
                    "props": sha256_file(props),
                    "audio": sha256_file(audio),
                    "renderer_source": source_tree_hash(
                        self.root,
                        ("renderer/src/*.tsx", "package-lock.json", "package.json"),
                    ),
                }
            )
            self._step(
                "render",
                renderer_key,
                [base_video],
                lambda: renderer.render(props, base_video),
                ("props", "tts"),
            )

            final_video = self.build / "video" / "video-factory-p1a.mp4"
            ffmpeg_version = run_command(["ffmpeg", "-version"]).stdout.splitlines()[0]
            mux_key = stable_hash(
                {
                    "ffmpeg": ffmpeg_version,
                    "base": sha256_file(base_video),
                    "captions": sha256_file(captions),
                    "settings": "libx264-yuv420p-tv+aac-copy+mov_text+no_metadata+faststart-v2",
                }
            )
            self._step(
                "mux",
                mux_key,
                [final_video],
                lambda: self._mux(base_video, captions, final_video, ffmpeg_version),
                ("render", "align"),
            )

            qa_dir = p1a_build / "qa"
            qa_report = qa_dir / "qa-report.json"
            sample_frames = [qa_dir / f"frame-{second:02d}.png" for second in (4, 12, 20)]
            qa_key = stable_hash({"version": "qa-p1a-v1", "video": sha256_file(final_video)})
            self._step(
                "qa",
                qa_key,
                [qa_report, *sample_frames],
                lambda: self._qa(final_video, qa_dir, qa_report),
                ("mux",),
            )

            self.state.finish_run(self.run_id, "DONE")
            result = {
                "status": "PASS",
                "technical_status": "PASS",
                "quality_status": "NOT_DONE",
                "quality_reason": (
                    "Voice naturalness, pronunciation, visual review, and pt-BR boundary "
                    "accuracy still require human review."
                ),
                "run_id": self.run_id,
                "invocation_id": self.invocation_id,
                "video": str(final_video),
                "sha256": sha256_file(final_video),
                "audio": str(audio),
                "word_timings": str(words),
                "captions_srt": str(captions),
                "captions_ass": str(captions_ass),
                "log": str(self.log_path),
                "executed_steps": sorted(self.executed, key=P1A_STEPS.index),
                "cache_hits": sorted(self.cache_hits, key=P1A_STEPS.index),
                "qa_report": str(qa_report),
            }
            self.logger.emit("run_done", **result)
            return result
        except SimulatedInterruption as error:
            self.state.finish_run(self.run_id, "INTERRUPTED", str(error))
            self.logger.emit("run_interrupted", error=str(error))
            raise
        except Exception as error:
            self.state.finish_run(self.run_id, "FAILED", str(error))
            self.logger.emit("run_failed", error=str(error))
            raise
        finally:
            self.state.close()

    @staticmethod
    def _write_validated(path: Path, spec: P1ASceneSpec) -> dict:
        atomic_json(path, spec.model_dump(mode="json"))
        return {
            "schema_version": spec.schema_version,
            "scene_count": len(spec.scenes),
            "tts_provider": spec.voice.provider,
            "caption_preset": spec.captions.preset,
        }

    @staticmethod
    def _compose_props(spec: P1ASceneSpec, words: Path, output: Path) -> dict:
        alignment = json.loads(words.read_text(encoding="utf-8"))
        payload = spec.model_dump(mode="json")
        payload["audioFile"] = "generated/p1a-narration.wav"
        payload["wordTimings"] = alignment["words"]
        atomic_json(output, payload)
        return {
            "word_count": len(alignment["words"]),
            "caption_group_count": alignment["checks"]["caption_group_count"],
            "burned_in_captions": True,
        }


def run_p1a(
    project_root: Path,
    fixture: Path | None = None,
    fail_after: str | None = None,
) -> dict:
    root = project_root.resolve()
    selected_fixture = fixture or root / "fixtures" / "p1a.json"
    return P1APipeline(root, selected_fixture, fail_after=fail_after).run()
