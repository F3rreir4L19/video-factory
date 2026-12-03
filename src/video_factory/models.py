from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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


class CreativeTemplateName(StrEnum):
    NARRATIVE_HOOK = "narrative_hook"
    LOCATION_CARD = "location_card"
    KINETIC_QUOTE = "kinetic_quote"
    EVIDENCE_BOARD = "evidence_board"
    SPLIT_FOCUS = "split_focus"
    RESOLUTION_CARD = "resolution_card"


class CreativeVisualPreset(StrEnum):
    RAINY_NIGHT = "rainy_night"
    WARM_APARTMENT = "warm_apartment"
    PHONE_GLOW = "phone_glow"
    PAPER_TRAIL = "paper_trail"
    COLD_HALLWAY = "cold_hallway"
    DAWN_RELIEF = "dawn_relief"


class MotionPreset(StrEnum):
    SLOW_PUSH = "slow_push"
    DRIFT_LEFT = "drift_left"
    DRIFT_RIGHT = "drift_right"
    PULSE_FOCUS = "pulse_focus"
    REVEAL_UP = "reveal_up"
    SETTLE = "settle"


class AssetId(StrEnum):
    RAIN_STREAKS = "rain_streaks"
    WINDOW_SHADOW = "window_shadow"
    PHONE_GLOW = "phone_glow"
    HALLWAY_LINES = "hallway_lines"
    RECEIPT_PAPER = "receipt_paper"
    CLOCK_FACE = "clock_face"


class ContentType(StrEnum):
    NARRATED_FICTION = "narrated_fiction"


class NarrativeStyle(StrEnum):
    EVERYDAY_MYSTERY = "everyday_mystery"
    SUSPENSE = "suspense"
    DRAMA = "drama"


class NarrativeRole(StrEnum):
    HOOK = "hook"
    SETUP = "setup"
    CONFLICT = "conflict"
    ESCALATION = "escalation"
    CLUE = "clue"
    TWIST = "twist"
    RESOLUTION = "resolution"
    AFTERMATH = "aftermath"


REQUIRED_NARRATIVE_ROLES = frozenset(
    {
        NarrativeRole.HOOK,
        NarrativeRole.CONFLICT,
        NarrativeRole.TWIST,
        NarrativeRole.RESOLUTION,
    }
)


class PlannerKind(StrEnum):
    MANUAL_ASSISTED = "manual_assisted"
    CHATGPT = "chatgpt"
    GEMINI = "gemini"
    ANTIGRAVITY = "antigravity"
    # MVP2-B: any OpenAI-compatible chat endpoint reached by the optional adapter.
    # Deliberately NOT mapped onto chatgpt/gemini/antigravity: those values mean a
    # human pasted a prompt into that product, not that an API adapter ran.
    OPENAI_COMPATIBLE = "openai_compatible"


def _reject_executable_or_remote_text(value: str) -> str:
    lowered = value.casefold()
    forbidden = (
        "http://",
        "https://",
        "file://",
        "data:",
        "javascript:",
        "<script",
        "__import__",
        "subprocess.",
        "os.system",
    )
    if any(token in lowered for token in forbidden):
        raise ValueError("remote references and executable payloads are forbidden")
    return value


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


class CreativeProject(StrictModel):
    project_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=64)
    title: str = Field(min_length=3, max_length=100)
    theme: str = Field(min_length=10, max_length=300)
    briefing: str = Field(min_length=30, max_length=1200)
    content_type: ContentType = Field(strict=False)
    language: Literal["pt-BR"]
    target_audience: str = Field(min_length=10, max_length=240)
    desired_duration_seconds: int = Field(ge=120, le=180)
    narrative_style: NarrativeStyle = Field(strict=False)
    synopsis: str = Field(min_length=30, max_length=800)
    full_script: str = Field(min_length=500, max_length=12000)

    _safe_text = field_validator(
        "title", "theme", "briefing", "target_audience", "synopsis", "full_script"
    )(_reject_executable_or_remote_text)


class CreativeVideoSettings(StrictModel):
    width: Literal[1080]
    height: Literal[1920]
    fps: Literal[30]
    background: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    timing: TimingSettings
    narration_direction: NarrationDirection
    default_transition: TransitionSettings
    timing_strategy: Literal["audio_first"]
    visual_offset_frames: Literal[-4]


class CreativeAssetReference(StrictModel):
    asset_id: AssetId = Field(strict=False)
    version: Literal["1.0"]


class AssetCatalogEntry(StrictModel):
    asset_id: AssetId = Field(strict=False)
    category: Literal["procedural_overlay", "procedural_object", "procedural_environment"]
    version: Literal["1.0"]
    origin: Literal["project-authored"]
    license: Literal["MIT"]
    renderer: Literal["remotion-4.0.548"]


class AssetCatalog(StrictModel):
    schema_version: Literal["1.0"]
    catalog_version: Literal["mvp2a-visual-library-v1"]
    assets: list[AssetCatalogEntry] = Field(min_length=6, max_length=6)

    @model_validator(mode="after")
    def require_complete_unique_catalog(self) -> "AssetCatalog":
        ids = [item.asset_id for item in self.assets]
        if len(ids) != len(set(ids)) or set(ids) != set(AssetId):
            raise ValueError("asset catalog must contain every allowlisted asset exactly once")
        return self


class CreativeScene(StrictModel):
    scene_id: str = Field(pattern=r"^scene-[0-9]{2}$")
    narrative_role: NarrativeRole = Field(strict=False)
    visual_intent: str = Field(min_length=10, max_length=240)
    template: CreativeTemplateName = Field(strict=False)
    visual_preset: CreativeVisualPreset = Field(strict=False)
    motion: MotionPreset = Field(strict=False)
    assets: list[CreativeAssetReference] = Field(default_factory=list, max_length=3)
    duration_seconds: float | None = Field(default=None, ge=2.0, le=30.0)
    title: str = Field(min_length=3, max_length=80)
    subtitle: str = Field(min_length=3, max_length=140)
    narration: str = Field(min_length=30, max_length=700)
    accent: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    narration_direction: NarrationDirection | None = None
    transition: TransitionSettings | None = None

    _safe_text = field_validator("visual_intent", "title", "subtitle", "narration")(
        _reject_executable_or_remote_text
    )

    @model_validator(mode="after")
    def require_narrative_template(self) -> "CreativeScene":
        allowed = {
            CreativeTemplateName.NARRATIVE_HOOK,
            CreativeTemplateName.LOCATION_CARD,
            CreativeTemplateName.KINETIC_QUOTE,
            CreativeTemplateName.EVIDENCE_BOARD,
            CreativeTemplateName.SPLIT_FOCUS,
            CreativeTemplateName.RESOLUTION_CARD,
        }
        if self.template not in allowed:
            raise ValueError("MVP2-A accepts only narrative template presets")
        return self


class CreativeProvenance(StrictModel):
    planner: PlannerKind = Field(strict=False)
    planner_version: str = Field(pattern=r"^[A-Za-z0-9._-]{1,40}$")
    prompt_version: Literal["mvp2a-creative-plan-v1", "mvp2b-creative-plan-v1"]
    created_date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    # Either the legacy MVP2-A literal or an opaque content hash of the briefing.
    # Never a free path: nothing reads this value back from disk.
    source_briefing: str = Field(
        pattern=r"^(?:briefing/mvp2a-first-story\.md|sha256:[0-9a-f]{64})$"
    )
    originality_declaration: Literal[True]


# Cross-field invariants of CreativePlan. They are plain functions so that the model
# validator and the planner's correction diagnostics evaluate the very same rules: the
# model stops at the first violation, the diagnostics report all of them.


def _raise_if(violation: str | None) -> None:
    if violation is not None:
        raise ValueError(violation)


def scene_id_violation(scene_ids: list[str]) -> str | None:
    expected = [f"scene-{index:02d}" for index in range(1, len(scene_ids) + 1)]
    if scene_ids != expected:
        return "scene_id values must be unique, contiguous, and ordered"
    return None


def narrative_roles_violation(roles: set[str]) -> str | None:
    if not REQUIRED_NARRATIVE_ROLES.issubset(roles):
        return "story requires hook, conflict, twist, and resolution"
    return None


def full_script_violation(full_script: str, narrations: list[str]) -> str | None:
    if full_script != "\n\n".join(narrations):
        return "full_script must exactly equal narration segments joined by blank lines"
    return None


def timing_duration_violation(mode: str, durations: list[object]) -> str | None:
    if mode == TimingMode.MANUAL:
        if any(duration is None for duration in durations):
            return "manual timing requires duration_seconds for every scene"
    elif any(duration is not None for duration in durations):
        return "duration_seconds is only accepted in manual timing mode"
    return None


def emphasis_violation(ranges: list[tuple[int, int]], word_count: int) -> str | None:
    previous_end = -1
    for start, end in sorted(ranges, key=lambda item: item[0]):
        if end >= word_count:
            return "Emphasis range exceeds narration word count"
        if start <= previous_end:
            return "Emphasis ranges must not overlap"
        previous_end = end
    return None


class CreativePlan(StrictModel):
    schema_version: Literal["2.0"]
    project: CreativeProject
    video: CreativeVideoSettings
    voice: KokoroVoiceSettings
    captions: CaptionSettings
    scenes: list[CreativeScene] = Field(min_length=10, max_length=24)
    metadata: CreativeProvenance

    @model_validator(mode="after")
    def require_complete_safe_story(self) -> "CreativePlan":
        _raise_if(scene_id_violation([scene.scene_id for scene in self.scenes]))
        _raise_if(narrative_roles_violation({scene.narrative_role for scene in self.scenes}))
        _raise_if(
            full_script_violation(
                self.project.full_script, [scene.narration for scene in self.scenes]
            )
        )
        _raise_if(
            timing_duration_violation(
                self.video.timing.mode, [scene.duration_seconds for scene in self.scenes]
            )
        )
        for scene in self.scenes:
            direction = scene.narration_direction or self.video.narration_direction
            _raise_if(
                emphasis_violation(
                    [(item.start_word_index, item.end_word_index) for item in direction.emphases],
                    len(scene.narration.split()),
                )
            )
        return self


class ProductionApproval(StrictModel):
    schema_version: Literal["1.0"]
    project_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["APPROVED"]
    approval_scope: Literal["technical_candidate_render"]
    approved_by: str = Field(pattern=r"^[A-Za-z0-9_. -]{3,80}$")
    approved_date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    human_quality_review: Literal["NOT_DONE"]

