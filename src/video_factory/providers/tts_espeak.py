from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from video_factory.models import SceneSpec
from video_factory.narration import ESPEAK_CAPABILITIES
from video_factory.subprocesses import run_command


class EspeakNgTTS:
    name = "espeak-ng"
    version = "1"
    capabilities = ESPEAK_CAPABILITIES

    def __init__(self, ffmpeg: str = "ffmpeg", executable: str = "espeak-ng"):
        self.ffmpeg = ffmpeg
        self.executable = executable

    def synthesize(self, spec: SceneSpec, output: Path) -> dict:
        if shutil.which(self.executable) is None:
            raise RuntimeError(
                "espeak-ng is required for truthful local pt-BR TTS; install it with "
                "sudo apt-get install espeak-ng"
            )
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="video-factory-tts-") as temp_dir:
            temp = Path(temp_dir)
            normalized: list[Path] = []
            for index, scene in enumerate(spec.scenes):
                raw = temp / f"scene-{index}-raw.wav"
                fixed = temp / f"scene-{index}.wav"
                run_command(
                    [
                        self.executable,
                        "-v",
                        "pt-br",
                        "-s",
                        str(spec.voice.speed),
                        "-w",
                        str(raw),
                        scene.narration,
                    ]
                )
                run_command(
                    [
                        self.ffmpeg,
                        "-v",
                        "error",
                        "-y",
                        "-i",
                        str(raw),
                        "-af",
                        f"apad,atrim=duration={scene.duration_seconds}",
                        "-ar",
                        "48000",
                        "-ac",
                        "1",
                        str(fixed),
                    ]
                )
                normalized.append(fixed)
            temporary_output = output.with_suffix(".tmp.wav")
            command = [self.ffmpeg, "-v", "error", "-y"]
            for path in normalized:
                command.extend(["-i", str(path)])
            inputs = "".join(f"[{index}:a]" for index in range(len(normalized)))
            command.extend(
                [
                    "-filter_complex",
                    f"{inputs}concat=n={len(normalized)}:v=0:a=1[out]",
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
        version = run_command([self.executable, "--version"]).stdout.splitlines()[0]
        return {
            "provider": self.name,
            "voice": "pt-br",
            "language": "pt-BR",
            "generated_locally": True,
            "version": version,
            "alignment_granularity": "scene",
        }

