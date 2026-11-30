from __future__ import annotations

from pathlib import Path

from video_factory.models import SceneSpec


def srt_timestamp(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},000"


class SceneAlignment:
    name = "scene-boundaries"
    version = "1"

    def align(self, spec: SceneSpec, output: Path) -> dict:
        output.parent.mkdir(parents=True, exist_ok=True)
        cues: list[str] = []
        start = 0
        for index, scene in enumerate(spec.scenes, start=1):
            end = start + scene.duration_seconds
            cues.append(
                f"{index}\n{srt_timestamp(start)} --> {srt_timestamp(end)}\n{scene.narration}\n"
            )
            start = end
        temporary = output.with_suffix(".tmp.srt")
        temporary.write_text("\n".join(cues), encoding="utf-8")
        temporary.replace(output)
        return {
            "provider": self.name,
            "language": "pt-BR",
            "granularity": "scene",
            "cue_count": len(spec.scenes),
            "word_level": False,
        }

