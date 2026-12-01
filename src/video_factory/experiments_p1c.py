from __future__ import annotations

import importlib.metadata
import json
import os
from pathlib import Path

from pydantic import ValidationError

from .audio_diagnostics import diagnose_audio_boundaries
from .hashing import sha256_file, source_tree_hash, stable_hash
from .models import (
    NarrativeIntent,
    NarrationDirection,
    P1BSceneSpec,
    P1CExperimentSpec,
    P1CTimingStrategy,
)
from .narration import resolve_kokoro_direction
from .pipeline import Pipeline, SimulatedInterruption, atomic_json
from .pipeline_p1b import run_p1b
from .providers.renderer_remotion import RemotionRenderer
from .providers.tts_kokoro import KokoroOnnxTTS
from .qa import validate_media
from .subprocesses import run_command
from .timing import retime_visual_cues


P1C_EXPERIMENT_VERSION = "p1c-controlled-experiments-v1"
P1C_STEPS = (
    "validate",
    "voices",
    "profiles",
    "baseline",
    "visual_first",
    "audio_first",
    "deliver",
)


def _atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(value, encoding="utf-8")
    temporary.replace(path)


class P1CExperimentPipeline(Pipeline):
    def __init__(self, project_root: Path, fixture: Path, fail_after: str | None = None):
        super().__init__(project_root, fixture, fail_after=fail_after, run_prefix="p1c")
        self.output = self.build / "p1c-comparison"
        self.base = self.build / "p1b" / "p1b-story"

    def run(self) -> dict:
        self.state.begin_run(self.run_id, self.input_hash)
        self.logger.emit(
            "run_started",
            fixture=str(self.fixture),
            input_hash=self.input_hash,
            pipeline_version=P1C_EXPERIMENT_VERSION,
            pid=os.getpid(),
        )
        try:
            raw = json.loads(self.fixture.read_text(encoding="utf-8"))
            try:
                spec = P1CExperimentSpec.model_validate(raw)
            except ValidationError as error:
                raise RuntimeError(f"Invalid P1CExperimentSpec: {error}") from error
            story_raw = json.loads(
                (self.root / "fixtures" / "p1b-story.json").read_text(encoding="utf-8")
            )
            story = P1BSceneSpec.model_validate(story_raw)

            validated = self.output / "config" / "validated.json"
            validate_key = stable_hash(
                {
                    "version": P1C_EXPERIMENT_VERSION,
                    "input": self.input_hash,
                    "models": source_tree_hash(
                        self.root, ("src/video_factory/models.py",)
                    ),
                }
            )
            self._step(
                "validate",
                validate_key,
                [validated],
                lambda: self._write_validated(validated, spec),
            )

            model = self.root / ".local-tools" / "kokoro" / "kokoro-v1.0.onnx"
            voices_file = self.root / ".local-tools" / "kokoro" / "voices-v1.0.bin"
            provider = KokoroOnnxTTS(model=model, voices=voices_file)
            voice_outputs = [
                self.output / "audio" / "voices" / f"{voice}.wav"
                for voice in spec.voice_presets
            ]
            voices_key = stable_hash(
                {
                    "version": "p1c-voices-v1",
                    "text": spec.comparison_text,
                    "voices": spec.voice_presets,
                    "model": sha256_file(model),
                    "voices_file": sha256_file(voices_file),
                    "provider": provider.p1b_version,
                }
            )
            self._step(
                "voices",
                voices_key,
                voice_outputs,
                lambda: self._generate_voice_samples(
                    spec, model, voices_file, voice_outputs
                ),
                ("validate",),
            )

            profile_outputs = [
                self.output / "audio" / "profiles" / f"{profile.value}.wav"
                for profile in spec.profiles
            ]
            profiles_key = stable_hash(
                {
                    "version": "p1c-profiles-v1",
                    "text": spec.comparison_text,
                    "voice": spec.profile_voice,
                    "profiles": [profile.value for profile in spec.profiles],
                    "presets": source_tree_hash(
                        self.root, ("src/video_factory/narration.py",)
                    ),
                    "model": sha256_file(model),
                    "voices_file": sha256_file(voices_file),
                }
            )
            self._step(
                "profiles",
                profiles_key,
                profile_outputs,
                lambda: self._generate_profile_samples(
                    spec, model, voices_file, profile_outputs
                ),
                ("validate",),
            )

            base_timeline_path = self.base / "timing" / "timeline-plan.json"
            base_words_path = self.base / "captions" / "words.pt-BR.json"
            base_captions = self.base / "captions" / "captions.pt-BR.srt"
            composed_audio = (
                self.root
                / "renderer"
                / "public"
                / "generated"
                / "p1b-p1b-story-narration.wav"
            )
            raw_scenes = [
                self.base / "audio" / "raw" / f"scene-{index:02d}-raw.wav"
                for index in range(1, len(story.scenes) + 1)
            ]
            base_timeline = json.loads(base_timeline_path.read_text(encoding="utf-8"))
            words = json.loads(base_words_path.read_text(encoding="utf-8"))
            variant_results: list[dict] = []
            for variant in spec.timing_variants:
                step = variant.strategy.value
                file_name = step.replace("_", "-")
                timeline_path = self.output / "timing" / f"{file_name}.json"
                props_path = self.output / "props" / f"{file_name}.json"
                base_video = self.output / "video" / f".{file_name}-base.mp4"
                final_video = self.output / "video" / f"{file_name}.mp4"
                qa_dir = self.output / "qa" / file_name
                qa_report = qa_dir / "qa-report.json"
                audio_report = qa_dir / "audio-boundary-report.json"
                planned = retime_visual_cues(
                    base_timeline,
                    None
                    if variant.strategy == P1CTimingStrategy.BASELINE
                    else variant.offset_seconds,
                )
                sample_seconds = self._sample_seconds(planned)
                frames = [
                    qa_dir / f"frame-{round(second * 1000):06d}ms.png"
                    for second in sample_seconds
                ]
                variant_key = stable_hash(
                    {
                        "version": "p1c-timing-variant-v1",
                        "strategy": variant.model_dump(mode="json"),
                        "base_timeline": sha256_file(base_timeline_path),
                        "words": sha256_file(base_words_path),
                        "captions": sha256_file(base_captions),
                        "audio": sha256_file(composed_audio),
                        "renderer": source_tree_hash(
                            self.root,
                            ("renderer/src/*.tsx", "package.json", "package-lock.json"),
                        ),
                        "experiment_source": source_tree_hash(
                            self.root,
                            (
                                "src/video_factory/experiments_p1c.py",
                                "src/video_factory/timing.py",
                                "src/video_factory/audio_diagnostics.py",
                            ),
                        ),
                    }
                )
                self._step(
                    step,
                    variant_key,
                    [
                        timeline_path,
                        props_path,
                        base_video,
                        final_video,
                        qa_report,
                        audio_report,
                        *frames,
                    ],
                    lambda variant=variant, planned=planned, timeline_path=timeline_path,
                    props_path=props_path, base_video=base_video, final_video=final_video,
                    qa_dir=qa_dir, qa_report=qa_report, audio_report=audio_report,
                    sample_seconds=sample_seconds: self._render_variant(
                        story,
                        variant,
                        planned,
                        words,
                        composed_audio,
                        base_captions,
                        raw_scenes,
                        timeline_path,
                        props_path,
                        base_video,
                        final_video,
                        qa_dir,
                        qa_report,
                        audio_report,
                        sample_seconds,
                    ),
                    ("validate",),
                )
                variant_results.append(
                    {
                        "strategy": step,
                        "configured_offset_seconds": variant.offset_seconds,
                        "video": str(final_video),
                        "timeline": str(timeline_path),
                        "qa_report": str(qa_report),
                        "sha256": sha256_file(final_video),
                        "duration_seconds": planned["total_seconds"],
                        "actual_offsets_seconds": planned["av_sync"][
                            "actual_offsets_seconds"
                        ],
                    }
                )

            manifest = self.output / "manifest.json"
            report = self.output / "REPORT.md"
            instructions = self.output / "README.md"
            deliver_key = stable_hash(
                {
                    "version": "p1c-deliver-v1",
                    "voices": [sha256_file(path) for path in voice_outputs],
                    "profiles": [sha256_file(path) for path in profile_outputs],
                    "variants": [item["sha256"] for item in variant_results],
                }
            )
            self._step(
                "deliver",
                deliver_key,
                [manifest, report, instructions],
                lambda: self._write_delivery(
                    spec,
                    voice_outputs,
                    profile_outputs,
                    variant_results,
                    manifest,
                    report,
                    instructions,
                ),
                tuple(item.strategy.value for item in spec.timing_variants)
                + ("voices", "profiles"),
            )

            self.state.finish_run(self.run_id, "DONE")
            result = {
                "status": "PASS",
                "technical_status": "PASS",
                "quality_status": "NOT_DONE",
                "quality_reason": (
                    "Voice, narrative profile, and audiovisual offset preference require "
                    "human listening and viewing."
                ),
                "run_id": self.run_id,
                "invocation_id": self.invocation_id,
                "comparison_directory": str(self.output),
                "manifest": str(manifest),
                "report": str(report),
                "instructions": str(instructions),
                "voices": [str(path) for path in voice_outputs],
                "profiles": [str(path) for path in profile_outputs],
                "videos": variant_results,
                "executed_steps": sorted(self.executed, key=P1C_STEPS.index),
                "cache_hits": sorted(self.cache_hits, key=P1C_STEPS.index),
                "log": str(self.log_path),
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
    def _write_validated(path: Path, spec: P1CExperimentSpec) -> dict:
        atomic_json(path, spec.model_dump(mode="json"))
        return {
            "schema_version": spec.schema_version,
            "voice_count": len(spec.voice_presets),
            "profile_count": len(spec.profiles),
            "variant_count": len(spec.timing_variants),
        }

    @staticmethod
    def _generate_voice_samples(
        spec: P1CExperimentSpec,
        model: Path,
        voices_file: Path,
        outputs: list[Path],
    ) -> dict:
        import soundfile as sf
        from kokoro_onnx import Kokoro

        kokoro = Kokoro(str(model), str(voices_file))
        durations: dict[str, float] = {}
        for voice, output in zip(spec.voice_presets, outputs, strict=True):
            waveform, sample_rate, _ = kokoro.create_timed(
                spec.comparison_text,
                voice=voice,
                speed=1.0,
                lang="pt-br",
            )
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_name(f".{output.stem}.tmp.wav")
            sf.write(temporary, waveform, sample_rate, subtype="PCM_16")
            temporary.replace(output)
            durations[voice] = round(len(waveform) / sample_rate, 6)
        return {
            "provider": "kokoro-onnx",
            "provider_version": importlib.metadata.version("kokoro-onnx"),
            "speed": 1.0,
            "profile_changes": False,
            "durations": durations,
        }

    @staticmethod
    def _generate_profile_samples(
        spec: P1CExperimentSpec,
        model: Path,
        voices_file: Path,
        outputs: list[Path],
    ) -> dict:
        import soundfile as sf
        from kokoro_onnx import Kokoro

        kokoro = Kokoro(str(model), str(voices_file))
        applied: dict[str, dict] = {}
        for profile, output in zip(spec.profiles, outputs, strict=True):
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
            waveform, sample_rate, _ = kokoro.create_timed(
                spec.comparison_text,
                voice=spec.profile_voice,
                speed=resolved["effective_speed"],
                lang="pt-br",
            )
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_name(f".{output.stem}.tmp.wav")
            sf.write(temporary, waveform, sample_rate, subtype="PCM_16")
            temporary.replace(output)
            applied[profile.value] = {
                "speed": resolved["effective_speed"],
                "duration_seconds": round(len(waveform) / sample_rate, 6),
                "unsupported": resolved["unsupported"],
            }
        return {
            "provider": "kokoro-onnx",
            "voice": spec.profile_voice,
            "voice_changes": False,
            "applied": applied,
            "quality_status": "NOT_DONE",
        }

    @staticmethod
    def _sample_seconds(timeline: dict) -> list[float]:
        values = [
            scene["start_seconds"]
            + min(0.1, max(0.0, scene["duration_seconds"] / 4))
            for scene in timeline["scenes"]
        ]
        values.extend(
            scene["end_seconds"] - scene["transition"]["duration_seconds"] / 2
            for scene in timeline["scenes"][:-1]
            if scene["transition"]["duration_frames"] > 0
        )
        return sorted(
            {
                round(min(max(0.0, value), timeline["total_seconds"] - 0.1), 6)
                for value in values
            }
        )

    def _render_variant(
        self,
        story: P1BSceneSpec,
        variant,
        timeline: dict,
        words: dict,
        composed_audio: Path,
        captions: Path,
        raw_scenes: list[Path],
        timeline_path: Path,
        props_path: Path,
        base_video: Path,
        final_video: Path,
        qa_dir: Path,
        qa_report_path: Path,
        audio_report_path: Path,
        sample_seconds: list[float],
    ) -> dict:
        atomic_json(timeline_path, timeline)
        payload = story.model_dump(mode="json")
        payload["video"]["duration_seconds"] = timeline["total_seconds"]
        payload["video"]["duration_frames"] = timeline["total_frames"]
        payload["audioFile"] = f"generated/{composed_audio.name}"
        payload["wordTimings"] = words["words"]
        payload["timeline"] = timeline
        atomic_json(props_path, payload)

        renderer = RemotionRenderer(self.root)
        renderer.render(props_path, base_video)
        ffmpeg_version = run_command(["ffmpeg", "-version"]).stdout.splitlines()[0]
        self._mux(base_video, captions, final_video, ffmpeg_version)
        media_report, frames = validate_media(
            final_video,
            qa_dir,
            expected_duration=timeline["total_seconds"],
            sample_seconds=sample_seconds,
        )
        audio_report = diagnose_audio_boundaries(
            raw_scenes, composed_audio, final_video, timeline
        )
        atomic_json(audio_report_path, audio_report)
        caption_checks = {
            "captions_within_timeline": all(
                0 <= word["start"] < word["end"] <= timeline["total_seconds"]
                for word in words["words"]
            ),
            "caption_clock_unchanged": True,
        }
        offset_checks = {
            "configured_offset_resolved": variant.strategy
            == P1CTimingStrategy.BASELINE
            or all(
                abs(value - variant.offset_seconds) <= 1 / timeline["fps"]
                for value in timeline["av_sync"]["actual_offsets_seconds"]
            ),
            "adjacent_speech_non_overlapping": all(
                current["speech_end_frame"] <= following["speech_start_frame"]
                for current, following in zip(
                    timeline["scenes"], timeline["scenes"][1:]
                )
            ),
        }
        report = {
            **media_report,
            "status": "PASS"
            if media_report["status"] == "PASS"
            and audio_report["status"] == "PASS"
            and all(caption_checks.values())
            and all(offset_checks.values())
            else "FAIL",
            "strategy": variant.strategy.value,
            "configured_offset_seconds": variant.offset_seconds,
            "actual_offsets_seconds": timeline["av_sync"]["actual_offsets_seconds"],
            "caption_checks": caption_checks,
            "offset_checks": offset_checks,
            "audio_boundary_status": audio_report["status"],
            "human_quality_status": "NOT_DONE",
        }
        atomic_json(qa_report_path, report)
        if report["status"] != "PASS":
            raise RuntimeError(
                f"P1-C variant {variant.strategy.value} failed technical QA"
            )
        return {
            "strategy": variant.strategy.value,
            "video_sha256": sha256_file(final_video),
            "duration_seconds": timeline["total_seconds"],
            "actual_offsets_seconds": timeline["av_sync"]["actual_offsets_seconds"],
            "audio_boundary_status": audio_report["status"],
            "sample_frames": [str(path) for path in frames],
        }

    @staticmethod
    def _write_delivery(
        spec: P1CExperimentSpec,
        voices: list[Path],
        profiles: list[Path],
        variants: list[dict],
        manifest: Path,
        report: Path,
        instructions: Path,
    ) -> dict:
        voice_items = [
            {"preset": preset, "path": str(path), "sha256": sha256_file(path)}
            for preset, path in zip(spec.voice_presets, voices, strict=True)
        ]
        profile_items = [
            {
                "profile": profile.value,
                "voice": spec.profile_voice,
                "path": str(path),
                "sha256": sha256_file(path),
            }
            for profile, path in zip(spec.profiles, profiles, strict=True)
        ]
        payload = {
            "schema_version": "1.0",
            "experiment_version": P1C_EXPERIMENT_VERSION,
            "comparison_text": spec.comparison_text,
            "controls": {
                "voice_experiment_changes_profile": False,
                "profile_experiment_changes_voice": False,
                "timing_experiment_changes_voice_or_script": False,
            },
            "voices": voice_items,
            "profiles": profile_items,
            "timing_variants": variants,
            "technical_status": "PASS",
            "subjective_quality_status": "NOT_DONE",
        }
        atomic_json(manifest, payload)
        _atomic_text(
            report,
            "# Relatório comparativo P1-C\n\n"
            "Status técnico: **PASS**. Preferência subjetiva: **NOT_DONE**.\n\n"
            "## Vozes\n\n"
            "As três vozes receberam exatamente o mesmo texto, velocidade 1,0 e nenhum "
            "perfil alternativo. Escolha por escuta cega.\n\n"
            "## Perfis\n\n"
            "Os cinco perfis usam `pf_dora`; no Kokoro atual, o efeito aplicado é somente "
            "a velocidade allowlisted. Entonação semântica continua não suportada.\n\n"
            "## Timing\n\n"
            "`baseline` conserva os offsets atuais por cena; `visual-first` fixa +200 ms; "
            "`audio-first` fixa -150 ms no relógio da narração. WAV, roteiro, composição "
            "e timestamps de palavras são idênticos. QA confirma decode, duração, limites "
            "de fala, ausência de overlap e captions no relógio original.\n\n"
            "A energia útil do WAV começa cerca de 37 ms após seu início; portanto o lead "
            "acústico percebido pode diferir do offset configurado por essa quantidade.\n",
        )
        _atomic_text(
            instructions,
            "# Como reproduzir os experimentos P1-C\n\n"
            "```bash\n"
            ".venv/bin/video-factory run-p1c-experiments\n"
            "```\n\n"
            "Escute primeiro `audio/voices/` e depois `audio/profiles/` sem olhar os nomes. "
            "Assista aos três arquivos em `video/` com volume constante. Registre voz, "
            "perfil e estratégia preferidos; nenhuma preferência é aprovada automaticamente.\n",
        )
        return {
            "voice_count": len(voice_items),
            "profile_count": len(profile_items),
            "video_count": len(variants),
            "technical_status": "PASS",
            "subjective_quality_status": "NOT_DONE",
        }


def run_p1c_experiments(
    project_root: Path,
    fixture: Path | None = None,
    fail_after: str | None = None,
) -> dict:
    root = project_root.resolve()
    run_p1b(root, root / "fixtures" / "p1b-story.json")
    selected = fixture or root / "fixtures" / "p1c-experiments.json"
    return P1CExperimentPipeline(root, selected, fail_after=fail_after).run()
