from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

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


class NarrationProfile(StrEnum):
    CONVERSATIONAL = "conversational"
    DOCUMENTARY = "documentary"
    EDUCATIONAL = "educational"
    SUSPENSE = "suspense"
    ENERGETIC = "energetic"


class NarrativeIntent(StrEnum):
    NEUTRAL = "neutral"
    WARM = "warm"
    AUTHORITATIVE = "authoritative"
    CURIOUS = "curious"
    TENSE = "tense"
    EXCITED = "excited"
    REFLECTIVE = "reflective"


class EmphasisLevel(StrEnum):
    MILD = "mild"
    STRONG = "strong"


class TimingMode(StrEnum):
    AUTOMATIC = "automatic"
    MANUAL = "manual"
    NARRATIVE = "narrative"


class TransitionType(StrEnum):
    CUT = "cut"
    FADE = "fade"
    SLIDE = "slide"
    ZOOM = "zoom"
    CROSSFADE = "crossfade"


class EasingPreset(StrEnum):
    LINEAR = "linear"
    EASE_IN = "ease_in"
    EASE_OUT = "ease_out"
    EASE_IN_OUT = "ease_in_out"


class P1CTimingStrategy(StrEnum):
    BASELINE = "baseline"
    VISUAL_FIRST = "visual_first"
    AUDIO_FIRST = "audio_first"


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


class KokoroVoiceSettings(StrictModel):
    provider: Literal["kokoro-onnx"]
    language: Literal["pt-BR"]
    preset: Literal["pf_dora", "pm_alex", "pm_santa"]
    speed: float = Field(ge=0.5, le=2.0)


class CaptionSettings(StrictModel):
    preset: Literal["karaoke-card-v1"]
    max_words_per_group: int = Field(ge=2, le=6)
    max_characters_per_group: int = Field(ge=20, le=42)


class EmphasisSpan(StrictModel):
    start_word_index: int = Field(ge=0)
    end_word_index: int = Field(ge=0)
    level: EmphasisLevel = Field(strict=False)

    @model_validator(mode="after")
    def require_ordered_range(self) -> "EmphasisSpan":
        if self.end_word_index < self.start_word_index:
            raise ValueError("Emphasis end_word_index must not precede start_word_index")
        return self


class NarrationDirection(StrictModel):
    profile: NarrationProfile = Field(strict=False)
    desired_speed: float | None = Field(default=None, ge=0.5, le=2.0)
    pause_before_seconds: float = Field(default=0.0, ge=0.0, le=3.0)
    pause_after_seconds: float = Field(default=0.0, ge=0.0, le=5.0)
    emphases: list[EmphasisSpan] = Field(default_factory=list, max_length=8)
    intensity: float = Field(default=0.5, ge=0.0, le=1.0)
    intent: NarrativeIntent = Field(default=NarrativeIntent.NEUTRAL, strict=False)


class TimingSettings(StrictModel):
    mode: TimingMode = Field(strict=False)
    leading_safety_seconds: float = Field(default=0.18, ge=0.1, le=1.0)
    trailing_safety_seconds: float = Field(default=0.3, ge=0.15, le=2.0)
    min_scene_duration_seconds: float = Field(default=3.0, ge=2.0, le=15.0)
    max_scene_duration_seconds: float = Field(default=15.0, ge=4.0, le=30.0)

    @model_validator(mode="after")
    def require_ordered_bounds(self) -> "TimingSettings":
        if self.max_scene_duration_seconds < self.min_scene_duration_seconds:
            raise ValueError("max_scene_duration_seconds must be >= min_scene_duration_seconds")
        return self


class TransitionSettings(StrictModel):
    type: TransitionType = Field(strict=False)
    duration_seconds: float = Field(ge=0.0, le=2.0)
    easing: EasingPreset = Field(strict=False)

    @model_validator(mode="after")
    def require_consistent_duration(self) -> "TransitionSettings":
        if self.type == TransitionType.CUT and self.duration_seconds != 0:
            raise ValueError("cut transition duration must be zero")
        if self.type != TransitionType.CUT and self.duration_seconds < 0.1:
            raise ValueError("non-cut transition duration must be at least 0.1 seconds")
        return self


class Scene(StrictModel):
    template: TemplateName = Field(strict=False)
    visual_preset: VisualPreset = Field(strict=False)
    duration_seconds: Literal[8]
    title: str = Field(min_length=3, max_length=60)
    subtitle: str = Field(min_length=3, max_length=90)
    narration: str = Field(min_length=10, max_length=180)
    accent: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class P1BVideoSettings(StrictModel):
    width: Literal[1080]
    height: Literal[1920]
    fps: Literal[30]
    background: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    timing: TimingSettings
    narration_direction: NarrationDirection
    default_transition: TransitionSettings


class P1BScene(StrictModel):
    template: TemplateName = Field(strict=False)
    visual_preset: VisualPreset = Field(strict=False)
    duration_seconds: float | None = Field(default=None, ge=2.0, le=30.0)
    title: str = Field(min_length=3, max_length=60)
    subtitle: str = Field(min_length=3, max_length=90)
    narration: str = Field(min_length=3, max_length=300)
    accent: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    narration_direction: NarrationDirection | None = None
    transition: TransitionSettings | None = None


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


class P1ASceneSpec(StrictModel):
    schema_version: Literal["1.1"]
    video: VideoSettings
    voice: KokoroVoiceSettings
    captions: CaptionSettings
    scenes: list[Scene] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def require_known_sequence(self) -> "P1ASceneSpec":
        expected = [
            TemplateName.TITLE_CARD,
            TemplateName.PAN_ZOOM,
            TemplateName.CALLOUT,
        ]
        if [scene.template for scene in self.scenes] != expected:
            raise ValueError("P1-A requires title_card, pan_zoom, callout in that order")
        if sum(scene.duration_seconds for scene in self.scenes) != self.video.duration_seconds:
            raise ValueError("Scene durations must equal video duration")
        return self


class P1BSceneSpec(StrictModel):
    schema_version: Literal["1.2"]
    video: P1BVideoSettings
    voice: KokoroVoiceSettings
    captions: CaptionSettings
    scenes: list[P1BScene] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def require_safe_contract(self) -> "P1BSceneSpec":
        expected = [
            TemplateName.TITLE_CARD,
            TemplateName.PAN_ZOOM,
            TemplateName.CALLOUT,
        ]
        if [scene.template for scene in self.scenes] != expected:
            raise ValueError("P1-B requires title_card, pan_zoom, callout in that order")
        if self.video.timing.mode == TimingMode.MANUAL:
            if any(scene.duration_seconds is None for scene in self.scenes):
                raise ValueError("Manual timing requires duration_seconds for every scene")
        elif any(scene.duration_seconds is not None for scene in self.scenes):
            raise ValueError("duration_seconds is only accepted in manual timing mode")

        for scene in self.scenes:
            direction = scene.narration_direction or self.video.narration_direction
            word_count = len(scene.narration.split())
            previous_end = -1
            for emphasis in sorted(direction.emphases, key=lambda item: item.start_word_index):
                if emphasis.end_word_index >= word_count:
                    raise ValueError("Emphasis range exceeds narration word count")
                if emphasis.start_word_index <= previous_end:
                    raise ValueError("Emphasis ranges must not overlap")
                previous_end = emphasis.end_word_index
        return self


class P1CTimingVariant(StrictModel):
    strategy: P1CTimingStrategy = Field(strict=False)
    offset_seconds: float = Field(ge=-0.5, le=0.5)

    @model_validator(mode="after")
    def require_strategy_offset(self) -> "P1CTimingVariant":
        if self.strategy == P1CTimingStrategy.BASELINE and self.offset_seconds != 0:
            raise ValueError("baseline offset_seconds must be zero")
        if self.strategy == P1CTimingStrategy.VISUAL_FIRST and self.offset_seconds <= 0:
            raise ValueError("visual_first offset_seconds must be positive")
        if self.strategy == P1CTimingStrategy.AUDIO_FIRST and self.offset_seconds >= 0:
            raise ValueError("audio_first offset_seconds must be negative")
        return self


class P1CExperimentSpec(StrictModel):
    schema_version: Literal["1.0"]
    source_fixture: Literal["p1b-story"]
    comparison_text: str = Field(min_length=20, max_length=600)
    voice_presets: list[Literal["pf_dora", "pm_alex", "pm_santa"]] = Field(
        min_length=3, max_length=3
    )
    profile_voice: Literal["pf_dora"]
    profiles: list[Annotated[NarrationProfile, Field(strict=False)]] = Field(
        min_length=5, max_length=5
    )
    timing_variants: list[P1CTimingVariant] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def require_complete_matrix(self) -> "P1CExperimentSpec":
        if set(self.voice_presets) != {"pf_dora", "pm_alex", "pm_santa"}:
            raise ValueError("P1-C requires the three reviewed Kokoro voice presets")
        if set(self.profiles) != set(NarrationProfile):
            raise ValueError("P1-C requires all five narrative profiles")
        if {item.strategy for item in self.timing_variants} != set(P1CTimingStrategy):
            raise ValueError("P1-C requires baseline, visual_first, and audio_first")
        return self

