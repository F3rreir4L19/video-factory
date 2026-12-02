from __future__ import annotations

import json
import os
import re
from pathlib import Path

from pydantic import ValidationError

from .audio import COMPOSITOR_VERSION, compose_timeline_audio
from .audio_diagnostics import diagnose_audio_boundaries
from .hashing import sha256_file, source_tree_hash, stable_hash
from .models import CreativePlan, P1BSceneSpec
from .pipeline import Pipeline, SimulatedInterruption, atomic_json
from .providers.alignment_kokoro import P1BKokoroDurationAlignment
from .providers.renderer_remotion import RemotionRenderer
from .providers.tts_kokoro import KokoroOnnxTTS
from .qa import validate_media
from .subprocesses import run_command
from .timing import TIMELINE_VERSION, resolve_timeline, retime_visual_cues


P1B_PIPELINE_VERSION = "p1b-v1"
P1B_STEPS = (
    "validate",
    "tts",
    "timing",
    "audio",
    "align",
    "props",
    "render",
    "mux",
    "qa",
)


class P1BPipeline(Pipeline):
    spec_model = P1BSceneSpec
    pipeline_version = P1B_PIPELINE_VERSION
    run_prefix = "p1b"
    build_namespace = "p1b"
    output_prefix = "video-factory-p1b"
    validation_label = "P1BSceneSpec"
    visual_offset_seconds: float | None = None
    duration_bounds: tuple[float, float] | None = None

    def __init__(self, project_root: Path, fixture: Path, fail_after: str | None = None):
        super().__init__(
            project_root, fixture, fail_after=fail_after, run_prefix=self.run_prefix
        )
        safe_stem = re.sub(r"[^a-z0-9-]+", "-", fixture.stem.lower()).strip("-")
        self.artifact_name = safe_stem or self.input_hash[:12]
        self.p1b_build = self.build / self.build_namespace / self.artifact_name

    def run(self) -> dict:
        self.state.begin_run(self.run_id, self.input_hash)
        self.logger.emit(
            "run_started",
            fixture=str(self.fixture),
            input_hash=self.input_hash,
            pipeline_version=self.pipeline_version,
            pid=os.getpid(),
        )
        try:
            raw = json.loads(self.fixture.read_text(encoding="utf-8"))
            try:
                spec = self.spec_model.model_validate(raw)
            except ValidationError as error:
                raise RuntimeError(f"Invalid {self.validation_label}: {error}") from error

            validated = self.p1b_build / "spec" / "validated.json"
            validate_key = stable_hash(
                {
                    "version": self.pipeline_version,
                    "input": self.input_hash,
                    "model_source": source_tree_hash(
                        self.root, ("src/video_factory/models.py",)
                    ),
                    "validation_context": getattr(self, "validation_context", {}),
                }
            )
            self._step(
                "validate",
                validate_key,
                [validated],
                lambda: self._write_validated(validated, spec),
            )

            scenes_dir = self.p1b_build / "audio" / "raw"
            scene_audio = [
                scenes_dir / f"scene-{index:02d}-raw.wav"
                for index in range(1, len(spec.scenes) + 1)
            ]
            raw_timings = self.p1b_build / "alignment" / "kokoro-phoneme-timings.json"
            direction_report = self.p1b_build / "audio" / "narration-direction.json"
            model = self.root / ".local-tools" / "kokoro" / "kokoro-v1.0.onnx"
            voices = self.root / ".local-tools" / "kokoro" / "voices-v1.0.bin"
            tts_provider = KokoroOnnxTTS(model=model, voices=voices)
            directions = [
                (scene.narration_direction or spec.video.narration_direction).model_dump(
                    mode="json"
                )
                for scene in spec.scenes
            ]
            tts_key = stable_hash(
                {
                    "version": tts_provider.p1b_version,
                    "voice": spec.voice.model_dump(mode="json"),
                    "directions": directions,
                    "texts": [scene.narration for scene in spec.scenes],
                    "model": sha256_file(model),
                    "voices": sha256_file(voices),
                    "provider_source": source_tree_hash(
                        self.root,
                        (
                            "src/video_factory/providers/tts_kokoro.py",
                            "src/video_factory/narration.py",
                        ),
                    ),
                }
            )
            self._step(
                "tts",
                tts_key,
                [*scene_audio, raw_timings, direction_report],
                lambda: tts_provider.synthesize_p1b(
                    spec, scenes_dir, raw_timings, direction_report
                ),
                ("validate",),
            )

            timeline_path = self.p1b_build / "timing" / "timeline-plan.json"
            timing_key = stable_hash(
                {
                    "version": TIMELINE_VERSION,
                    "pipeline_version": self.pipeline_version,
                    "visual_offset_seconds": self.visual_offset_seconds,
                    "duration_bounds": self.duration_bounds,
                    "timings": sha256_file(raw_timings),
                    "policy": spec.video.timing.model_dump(mode="json"),
                    "direction_pauses": directions,
                    "transitions": [
                        (scene.transition or spec.video.default_transition).model_dump(
                            mode="json"
                        )
                        for scene in spec.scenes
                    ],
                    "source": source_tree_hash(
                        self.root, ("src/video_factory/timing.py",)
                    ),
                }
            )
            self._step(
                "timing",
                timing_key,
                [timeline_path],
                lambda: self._resolve_timeline(spec, raw_timings, timeline_path),
                ("validate", "tts"),
            )
            timeline = json.loads(timeline_path.read_text(encoding="utf-8"))

            composed_audio = (
                self.root
                / "renderer"
                / "public"
                / "generated"
                / f"{self.run_prefix}-{self.artifact_name}-narration.wav"
            )
            audio_manifest = self.p1b_build / "audio" / "compositor-manifest.json"
            audio_key = stable_hash(
                {
                    "version": COMPOSITOR_VERSION,
                    "timeline": sha256_file(timeline_path),
                    "scenes": [sha256_file(path) for path in scene_audio],
                    "source": source_tree_hash(
                        self.root, ("src/video_factory/audio.py",)
                    ),
                }
            )
            self._step(
                "audio",
                audio_key,
                [composed_audio, audio_manifest],
                lambda: self._compose_audio(
                    scene_audio, timeline, composed_audio, audio_manifest
                ),
                ("tts", "timing"),
            )

            words = self.p1b_build / "captions" / "words.pt-BR.json"
            captions = self.p1b_build / "captions" / "captions.pt-BR.srt"
            captions_ass = self.p1b_build / "captions" / "captions.pt-BR.ass"
            align_provider = P1BKokoroDurationAlignment()
            align_key = stable_hash(
                {
                    "version": align_provider.version,
                    "timings": sha256_file(raw_timings),
                    "timeline": sha256_file(timeline_path),
                    "captions": spec.captions.model_dump(mode="json"),
                    "source": source_tree_hash(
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
                    timeline_path,
                    words,
                    captions,
                    captions_ass,
                ),
                ("tts", "timing"),
            )

            props = self.p1b_build / "spec" / "render-props.json"
            props_key = stable_hash(
                {
                    "version": f"{self.pipeline_version}-render-props-v1",
                    "validated": sha256_file(validated),
                    "timeline": sha256_file(timeline_path),
                    "words": sha256_file(words),
                    "audio": sha256_file(composed_audio),
                }
            )
            self._step(
                "props",
                props_key,
                [props],
                lambda: self._compose_props(
                    spec, timeline, words, composed_audio.name, props
                ),
                ("validate", "timing", "audio", "align"),
            )

            base_video = self.p1b_build / "video" / "base.mp4"
            renderer = RemotionRenderer(self.root)
            renderer_key = stable_hash(
                {
                    "version": renderer.version,
                    "props": sha256_file(props),
                    "audio": sha256_file(composed_audio),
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
                ("props", "audio"),
            )

            final_video = self.build / "video" / f"{self.output_prefix}-{self.artifact_name}.mp4"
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

            qa_dir = self.p1b_build / "qa"
            qa_report = qa_dir / "qa-report.json"
            audio_report = qa_dir / "audio-boundary-report.json"
            sample_seconds = [
                min(
                    scene["start_seconds"] + scene["duration_seconds"] / 2,
                    timeline["total_seconds"] - 0.1,
                )
                for scene in timeline["scenes"]
            ]
            sample_seconds.extend(
                scene["end_seconds"]
                - scene["transition"]["duration_seconds"] / 2
                for scene in timeline["scenes"][:-1]
                if scene["transition"]["duration_frames"] > 0
            )
            sample_seconds.sort()
            sample_frames = [
                qa_dir / f"frame-{round(second * 1000):06d}ms.png"
                for second in sample_seconds
            ]
            qa_key = stable_hash(
                {
                    "version": f"qa-{self.pipeline_version}-v1",
                    "video": sha256_file(final_video),
                    "audio": sha256_file(composed_audio),
                    "timeline": sha256_file(timeline_path),
                    "words": sha256_file(words),
                    "source": source_tree_hash(
                        self.root,
                        (
                            "src/video_factory/qa.py",
                            "src/video_factory/audio_diagnostics.py",
                        ),
                    ),
                }
            )
            self._step(
                "qa",
                qa_key,
                [qa_report, audio_report, *sample_frames],
                lambda: self._qa_p1b(
                    final_video,
                    scene_audio,
                    composed_audio,
                    timeline,
                    words,
                    qa_dir,
                    qa_report,
                    audio_report,
                    sample_seconds,
                ),
                ("mux",),
            )

            self.state.finish_run(self.run_id, "DONE")
            result = {
                "status": "PASS",
                "technical_status": "PASS",
                "quality_status": "NOT_DONE",
                "quality_reason": (
                    "Narration naturalness, perceived first-phoneme quality, and visual "
                    "direction require human review."
                ),
                "run_id": self.run_id,
                "invocation_id": self.invocation_id,
                "video": str(final_video),
                "sha256": sha256_file(final_video),
                "audio": str(composed_audio),
                "timeline": str(timeline_path),
                "direction_report": str(direction_report),
                "word_timings": str(words),
                "qa_report": str(qa_report),
                "audio_boundary_report": str(audio_report),
                "log": str(self.log_path),
                "executed_steps": sorted(self.executed, key=P1B_STEPS.index),
                "cache_hits": sorted(self.cache_hits, key=P1B_STEPS.index),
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
    def _write_validated(path: Path, spec: P1BSceneSpec | CreativePlan) -> dict:
        atomic_json(path, spec.model_dump(mode="json"))
        return {
            "schema_version": spec.schema_version,
            "scene_count": len(spec.scenes),
            "timing_mode": spec.video.timing.mode,
            "tts_provider": spec.voice.provider,
        }

    def _resolve_timeline(
        self, spec: P1BSceneSpec | CreativePlan, raw_timings: Path, output: Path
    ) -> dict:
        payload = resolve_timeline(
            spec, json.loads(raw_timings.read_text(encoding="utf-8"))
        )
        if self.visual_offset_seconds is not None:
            payload = retime_visual_cues(payload, self.visual_offset_seconds)
        if self.duration_bounds is not None:
            minimum, maximum = self.duration_bounds
            if not minimum <= payload["total_seconds"] <= maximum:
                raise RuntimeError(
                    f"Resolved duration {payload['total_seconds']:.3f}s is outside "
                    f"the required {minimum:.0f}-{maximum:.0f}s range"
                )
        atomic_json(output, payload)
        return {
            "mode": payload["mode"],
            "total_frames": payload["total_frames"],
            "total_seconds": payload["total_seconds"],
        }

    @staticmethod
    def _compose_audio(
        scenes: list[Path], timeline: dict, output: Path, manifest: Path
    ) -> dict:
        details = compose_timeline_audio(scenes, timeline, output)
        atomic_json(
            manifest,
            {
                **details,
                "output": str(output),
                "scene_inputs": [
                    {"path": str(path), "sha256": sha256_file(path)} for path in scenes
                ],
            },
        )
        return details

    @staticmethod
    def _compose_props(
        spec: P1BSceneSpec | CreativePlan,
        timeline: dict,
        words: Path,
        audio_name: str,
        output: Path,
    ) -> dict:
        alignment = json.loads(words.read_text(encoding="utf-8"))
        payload = spec.model_dump(mode="json")
        payload["video"]["duration_seconds"] = timeline["total_seconds"]
        payload["video"]["duration_frames"] = timeline["total_frames"]
        payload["audioFile"] = f"generated/{audio_name}"
        payload["wordTimings"] = alignment["words"]
        payload["timeline"] = timeline
        atomic_json(output, payload)
        return {
            "word_count": len(alignment["words"]),
            "total_frames": timeline["total_frames"],
            "transition_types": [
                scene["transition"]["type"] for scene in timeline["scenes"]
            ],
        }

    @staticmethod
    def _qa_p1b(
        video: Path,
        raw_scenes: list[Path],
        composed_audio: Path,
        timeline: dict,
        words_path: Path,
        qa_dir: Path,
        report_path: Path,
        audio_report_path: Path,
        sample_seconds: list[float],
    ) -> dict:
        media_report, frames = validate_media(
            video,
            qa_dir,
            expected_duration=timeline["total_seconds"],
            sample_seconds=sample_seconds,
        )
        words = json.loads(words_path.read_text(encoding="utf-8"))["words"]
        caption_checks = {
            "captions_within_timeline": all(
                0 <= word["start"] < word["end"] <= timeline["total_seconds"]
                for word in words
            ),
            "captions_within_scene_speech": all(
                timeline["scenes"][word["scene_index"]]["speech_start_seconds"]
                <= word["start"]
                and word["end"]
                <= timeline["scenes"][word["scene_index"]]["speech_end_seconds"]
                for word in words
            ),
        }
        transition_checks = {
            "configured_transitions_present": all(
                "type" in scene["transition"] and "duration_frames" in scene["transition"]
                for scene in timeline["scenes"]
            ),
            "timeline_checks_pass": all(timeline["checks"].values()),
        }
        audio_report = diagnose_audio_boundaries(
            raw_scenes, composed_audio, video, timeline
        )
        atomic_json(audio_report_path, audio_report)
        report = {
            **media_report,
            "status": "PASS"
            if media_report["status"] == "PASS"
            and audio_report["status"] == "PASS"
            and all(caption_checks.values())
            and all(transition_checks.values())
            else "FAIL",
            "expected_timeline": timeline,
            "caption_checks": caption_checks,
            "transition_checks": transition_checks,
            "audio_boundary_status": audio_report["status"],
            "human_narration_review": "NOT_DONE",
            "human_visual_review": "NOT_DONE",
        }
        atomic_json(report_path, report)
        if report["status"] != "PASS":
            raise RuntimeError("P1-B technical QA failed; inspect qa-report.json")
        return {
            "technical_status": "PASS",
            "full_decode": report["checks"]["full_decode"],
            "audio_boundaries": audio_report["status"],
            "sample_frames": [str(frame) for frame in frames],
        }


def run_p1b(
    project_root: Path,
    fixture: Path | None = None,
    fail_after: str | None = None,
) -> dict:
    root = project_root.resolve()
    selected_fixture = fixture or root / "fixtures" / "p1b-informative.json"
    return P1BPipeline(root, selected_fixture, fail_after=fail_after).run()


def run_p1b_demos(project_root: Path) -> dict:
    root = project_root.resolve()
    results = [
        run_p1b(root, root / "fixtures" / "p1b-informative.json"),
        run_p1b(root, root / "fixtures" / "p1b-story.json"),
    ]
    return {
        "status": "PASS" if all(item["status"] == "PASS" for item in results) else "FAIL",
        "technical_status": "PASS",
        "quality_status": "NOT_DONE",
        "videos": results,
    }
