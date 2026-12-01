from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from .hashing import sha256_file, source_tree_hash, stable_hash
from .models import SceneSpec
from .providers.alignment_scene import SceneAlignment
from .providers.renderer_remotion import RemotionRenderer
from .providers.tts_espeak import EspeakNgTTS
from .qa import validate_media
from .state import StateStore
from .subprocesses import run_command


PIPELINE_VERSION = "mvp1-v1"
STEPS = ("validate", "tts", "align", "render", "mux", "qa")


class SimulatedInterruption(RuntimeError):
    pass


class JsonlLogger:
    def __init__(self, path: Path, invocation_id: str, run_id: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.invocation_id = invocation_id
        self.run_id = run_id

    def emit(self, event: str, **fields: object) -> None:
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "event": event,
            "invocation_id": self.invocation_id,
            "run_id": self.run_id,
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


class Pipeline:
    def __init__(
        self,
        project_root: Path,
        fixture: Path,
        fail_after: str | None = None,
        *,
        run_prefix: str = "mvp1",
    ):
        self.root = project_root.resolve()
        self.fixture = fixture.resolve()
        self.fail_after = fail_after
        self.build = self.root / "build"
        self.input_hash = sha256_file(self.fixture)
        self.run_id = f"{run_prefix}-{self.input_hash[:16]}"
        self.invocation_id = uuid.uuid4().hex[:12]
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        self.log_path = self.build / "logs" / f"{stamp}-{self.invocation_id}.jsonl"
        self.logger = JsonlLogger(self.log_path, self.invocation_id, self.run_id)
        self.state = StateStore(self.build / "state.sqlite3")
        self.executed: set[str] = set()
        self.cache_hits: set[str] = set()

    def _step(
        self,
        name: str,
        cache_key: str,
        outputs: list[Path],
        operation: Callable[[], dict],
        dependencies: tuple[str, ...] = (),
    ) -> dict:
        forced = any(dependency in self.executed for dependency in dependencies)
        cache = self.state.cache_status(self.run_id, name, cache_key, outputs)
        if cache.valid and not forced:
            self.cache_hits.add(name)
            self.logger.emit(
                "step_cache_hit",
                step=name,
                cache_key=cache_key,
                outputs=[str(path) for path in outputs],
            )
            return {"cache": "hit"}
        reason = "upstream_regenerated" if forced else cache.reason
        self.logger.emit("step_cache_miss", step=name, reason=reason, cache_key=cache_key)
        self.state.start_step(self.run_id, name, cache_key)
        started = time.monotonic()
        try:
            details = operation()
            for output in outputs:
                if not output.is_file():
                    raise RuntimeError(f"Step {name} did not create {output}")
            details = {**details, "elapsed_seconds": round(time.monotonic() - started, 3)}
            self.state.finish_step(self.run_id, name, outputs, details)
            self.executed.add(name)
            self.logger.emit(
                "step_done",
                step=name,
                cache_key=cache_key,
                outputs=[
                    {
                        "path": str(path),
                        "sha256": sha256_file(path),
                        "size_bytes": path.stat().st_size,
                    }
                    for path in outputs
                ],
                details=details,
            )
        except Exception as error:
            self.state.fail_step(self.run_id, name, str(error))
            self.logger.emit("step_failed", step=name, error=str(error))
            raise
        if self.fail_after == name:
            message = f"Simulated interruption after completed step: {name}"
            self.logger.emit("simulated_interruption", step=name)
            raise SimulatedInterruption(message)
        return details

    def run(self) -> dict:
        self.state.begin_run(self.run_id, self.input_hash)
        self.logger.emit(
            "run_started",
            fixture=str(self.fixture),
            input_hash=self.input_hash,
            pipeline_version=PIPELINE_VERSION,
            pid=os.getpid(),
        )
        try:
            raw = json.loads(self.fixture.read_text(encoding="utf-8"))
            try:
                spec = SceneSpec.model_validate(raw)
            except ValidationError as error:
                raise RuntimeError(f"Invalid SceneSpec: {error}") from error

            props = self.build / "spec" / "render-props.json"
            props_payload = spec.model_dump(mode="json")
            props_payload["audioFile"] = "generated/narration.wav"
            validate_key = stable_hash(
                {
                    "version": PIPELINE_VERSION,
                    "input": self.input_hash,
                    "model_source": source_tree_hash(self.root, ("src/video_factory/models.py",)),
                }
            )
            self._step(
                "validate",
                validate_key,
                [props],
                lambda: self._write_props(props, props_payload),
            )

            audio = self.root / "renderer" / "public" / "generated" / "narration.wav"
            local_espeak = self.root / ".local-tools" / "usr" / "bin" / "espeak-ng"
            tts_provider = EspeakNgTTS(
                executable=str(local_espeak) if local_espeak.is_file() else "espeak-ng"
            )
            tts_key = stable_hash(
                {
                    "version": tts_provider.version,
                    "voice": spec.voice.model_dump(mode="json"),
                    "texts": [scene.narration for scene in spec.scenes],
                    "durations": [scene.duration_seconds for scene in spec.scenes],
                }
            )
            self._step(
                "tts",
                tts_key,
                [audio],
                lambda: tts_provider.synthesize(spec, audio),
                ("validate",),
            )

            captions = self.build / "captions" / "captions.pt-BR.srt"
            align_provider = SceneAlignment()
            align_key = stable_hash(
                {
                    "version": align_provider.version,
                    "texts": [scene.narration for scene in spec.scenes],
                    "durations": [scene.duration_seconds for scene in spec.scenes],
                }
            )
            self._step(
                "align",
                align_key,
                [captions],
                lambda: align_provider.align(spec, captions),
                ("validate",),
            )

            base_video = self.build / "video" / "mvp1-base.mp4"
            renderer = RemotionRenderer(self.root)
            renderer_key = stable_hash(
                {
                    "version": renderer.version,
                    "props": sha256_file(props),
                    "audio": sha256_file(audio),
                    "renderer_source": source_tree_hash(
                        self.root, ("renderer/src/*.tsx", "package-lock.json", "package.json")
                    ),
                }
            )
            self._step(
                "render",
                renderer_key,
                [base_video],
                lambda: renderer.render(props, base_video),
                ("validate", "tts"),
            )

            final_video = self.build / "video" / "video-factory-mvp1.mp4"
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

            qa_dir = self.build / "qa"
            qa_report = qa_dir / "qa-report.json"
            sample_frames = [qa_dir / f"frame-{second:02d}.png" for second in (4, 12, 20)]
            qa_key = stable_hash({"version": "qa-v1", "video": sha256_file(final_video)})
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
                "run_id": self.run_id,
                "invocation_id": self.invocation_id,
                "video": str(final_video),
                "sha256": sha256_file(final_video),
                "log": str(self.log_path),
                "executed_steps": sorted(self.executed, key=STEPS.index),
                "cache_hits": sorted(self.cache_hits, key=STEPS.index),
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
    def _write_props(path: Path, payload: dict) -> dict:
        atomic_json(path, payload)
        return {"schema_version": payload["schema_version"], "scene_count": len(payload["scenes"])}

    @staticmethod
    def _mux(base: Path, captions: Path, output: Path, ffmpeg_version: str) -> dict:
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_name(f".{output.stem}.tmp{output.suffix}")
        temporary.unlink(missing_ok=True)
        run_command(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(base),
                "-i",
                str(captions),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-map",
                "1:0",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-vf",
                "scale=in_range=pc:out_range=tv,format=yuv420p",
                "-color_range",
                "tv",
                "-c:a",
                "copy",
                "-c:s",
                "mov_text",
                "-metadata:s:s:0",
                "language=por",
                "-map_metadata",
                "-1",
                "-metadata",
                "creation_time=1970-01-01T00:00:00Z",
                "-movflags",
                "+faststart",
                str(temporary),
            ]
        )
        temporary.replace(output)
        return {"ffmpeg": ffmpeg_version, "subtitle_codec": "mov_text", "language": "por"}

    @staticmethod
    def _qa(video: Path, qa_dir: Path, report_path: Path) -> dict:
        report, frames = validate_media(video, qa_dir)
        atomic_json(report_path, report)
        return {
            "technical_status": report["status"],
            "full_decode": report["checks"]["full_decode"],
            "sample_frames": [str(frame) for frame in frames],
        }


def run_mvp1(
    project_root: Path, fixture: Path | None = None, fail_after: str | None = None
) -> dict:
    root = project_root.resolve()
    selected_fixture = fixture or root / "fixtures" / "mvp1.json"
    return Pipeline(root, selected_fixture, fail_after=fail_after).run()


def read_state(project_root: Path) -> dict:
    path = project_root / "build" / "state.sqlite3"
    if not path.is_file():
        return {"runs": [], "steps": [], "artifacts": []}
    with sqlite3.connect(path) as database:
        database.row_factory = sqlite3.Row
        return {
            table: [dict(row) for row in database.execute(f"SELECT * FROM {table} ORDER BY rowid")]
            for table in ("runs", "steps", "artifacts")
        }

