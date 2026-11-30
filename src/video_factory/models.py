from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TemplateName(StrEnum):
    TITLE_CARD = "title_card"
    PAN_ZOOM = "pan_zoom"
    CALLOUT = "callout"


class VisualPreset(StrEnum):
    MIDNIGHT_CYAN = "midnight_cyan"
    PAPER_MAP = "paper_map"
    SIGNAL_VIOLET = "signal_violet"


class VideoSettings(StrictModel):
    width: Literal[1080]
    height: Literal[1920]
    fps: Literal[30]
    duration_seconds: Literal[24]
    background: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class VoiceSettings(StrictModel):
    provider: Literal["espeak-ng"]
    language: Literal["pt-BR"]
    preset: Literal["pt-br-default"]
    speed: int = Field(ge=120, le=180)


class Scene(StrictModel):
    template: TemplateName = Field(strict=False)
    visual_preset: VisualPreset = Field(strict=False)
    duration_seconds: Literal[8]
    title: str = Field(min_length=3, max_length=60)
    subtitle: str = Field(min_length=3, max_length=90)
    narration: str = Field(min_length=10, max_length=180)
    accent: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class SceneSpec(StrictModel):
    schema_version: Literal["1.0"]
    video: VideoSettings
    voice: VoiceSettings
    scenes: list[Scene] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def require_known_sequence(self) -> "SceneSpec":
        expected = [
            TemplateName.TITLE_CARD,
            TemplateName.PAN_ZOOM,
            TemplateName.CALLOUT,
        ]
        if [scene.template for scene in self.scenes] != expected:
            raise ValueError("MVP1 requires title_card, pan_zoom, callout in that order")
        if sum(scene.duration_seconds for scene in self.scenes) != self.video.duration_seconds:
            raise ValueError("Scene durations must equal video duration")
        return self

