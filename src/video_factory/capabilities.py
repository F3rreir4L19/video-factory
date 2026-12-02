"""Machine-readable capability catalog for CreativePlan 2.0.

Everything here is *derived* from the real contracts (pydantic models, the exported
JSON Schema, ``library/assets/catalog.json`` and ``narration.py``). There is no
second hand-written list of templates or presets: if a contract changes, the catalog
changes with it, and ``tests/test_mvp2b_capabilities.py`` fails if the committed
snapshot or the renderer drift away.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, get_args

from pydantic import ValidationError

from .hashing import sha256_file, stable_hash
from .models import (
    REQUIRED_NARRATIVE_ROLES,
    AssetCatalog,
    CaptionSettings,
    ContentType,
    CreativePlan,
    CreativeProject,
    CreativeProvenance,
    CreativeScene,
    CreativeTemplateName,
    CreativeVideoSettings,
    CreativeVisualPreset,
    EasingPreset,
    EmphasisLevel,
    KokoroVoiceSettings,
    MotionPreset,
    NarrationProfile,
    NarrativeIntent,
    NarrativeRole,
    NarrativeStyle,
    PlannerKind,
    TimingMode,
    TimingSettings,
    TransitionSettings,
    TransitionType,
)
from .narration import KOKORO_CAPABILITIES, PROFILE_SPEEDS

CAPABILITIES_SCHEMA_VERSION = "1.0"
PLANNER_PROMPT_VERSION = "mvp2b-creative-plan-v1"
CAPABILITIES_SNAPSHOT = Path("docs") / "mvp2b" / "capabilities.json"


def _values(enum_type: Any) -> list[str]:
    return [item.value for item in enum_type]


def _bounds(model: Any, field: str) -> dict[str, Any]:
    """Numeric/length limits of one field, read from the model's own JSON Schema."""
    properties = model.model_json_schema()["properties"][field]
    keys = ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "pattern")
    return {key: properties[key] for key in keys if key in properties}


def _literal_values(model: Any, field: str) -> list[Any]:
    annotation = model.model_fields[field].annotation
    return list(get_args(annotation))


def _only(model: Any, field: str) -> Any:
    values = _literal_values(model, field)
    if len(values) != 1:
        raise RuntimeError(f"{model.__name__}.{field} is expected to be a single-value Literal")
    return values[0]


def load_catalog(project_root: Path) -> tuple[Path, AssetCatalog]:
    path = project_root / "library" / "assets" / "catalog.json"
    try:
        return path, AssetCatalog.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise RuntimeError(f"Invalid or missing asset catalog: {error}") from error


def build_capabilities(project_root: Path) -> dict[str, Any]:
    """Deterministic capability description. No timestamps, no host paths."""
    catalog_path, catalog = load_catalog(project_root)
    schema_hash = stable_hash(CreativePlan.model_json_schema())

    capabilities: dict[str, Any] = {
        "capabilities_schema_version": CAPABILITIES_SCHEMA_VERSION,
        "creative_plan": {
            "schema_version": "2.0",
            "json_schema_sha256": schema_hash,
            "planner_prompt_version": PLANNER_PROMPT_VERSION,
        },
        "project": {
            "content_types": _values(ContentType),
            "narrative_styles": _values(NarrativeStyle),
            "language": _literal_values(CreativeProject, "language"),
            "desired_duration_seconds": _bounds(CreativeProject, "desired_duration_seconds"),
            "scene_count": _bounds_from_plan_scenes(),
            "limits": {
                name: _bounds(CreativeProject, name)
                for name in ("title", "theme", "briefing", "target_audience", "synopsis", "full_script")
            },
            "project_id_pattern": _bounds(CreativeProject, "project_id")["pattern"],
        },
        "video": {
            "width": _only(CreativeVideoSettings, "width"),
            "height": _only(CreativeVideoSettings, "height"),
            "fps": _only(CreativeVideoSettings, "fps"),
            "timing_strategy": _only(CreativeVideoSettings, "timing_strategy"),
            "visual_offset_frames": _only(CreativeVideoSettings, "visual_offset_frames"),
            "timing_modes": _values(TimingMode),
            "timing_limits": {
                name: _bounds(TimingSettings, name)
                for name in (
                    "leading_safety_seconds",
                    "trailing_safety_seconds",
                    "min_scene_duration_seconds",
                    "max_scene_duration_seconds",
                )
            },
        },
        "scenes": {
            "templates": _values(CreativeTemplateName),
            "visual_presets": _values(CreativeVisualPreset),
            "motions": _values(MotionPreset),
            "narrative_roles": _values(NarrativeRole),
            "required_narrative_roles": sorted(role.value for role in REQUIRED_NARRATIVE_ROLES),
            "scene_id_pattern": _bounds(CreativeScene, "scene_id")["pattern"],
            "max_assets_per_scene": _bounds(CreativeScene, "assets")["maxItems"],
            "duration_seconds": _bounds(CreativeScene, "duration_seconds"),
            "limits": {
                name: _bounds(CreativeScene, name)
                for name in ("visual_intent", "title", "subtitle", "narration", "accent")
            },
        },
        "transitions": {
            "types": _values(TransitionType),
            "easing": _values(EasingPreset),
            "duration_seconds": _bounds(TransitionSettings, "duration_seconds"),
            "rules": [
                "cut requires duration_seconds == 0",
                "non-cut requires duration_seconds >= 0.1",
            ],
        },
        "narration": {
            "profiles": _values(NarrationProfile),
            "intents": _values(NarrativeIntent),
            "emphasis_levels": _values(EmphasisLevel),
            "profile_speed_multipliers": {key.value: value for key, value in PROFILE_SPEEDS.items()},
            # The schema accepts these controls; the current TTS engine does NOT apply
            # them. Reported here so a planner does not rely on them for audible effect.
            "tts_applied_controls": sorted(
                name for name, applied in KOKORO_CAPABILITIES.as_dict().items() if applied
            ),
            "tts_accepted_but_not_applied": sorted(
                name for name, applied in KOKORO_CAPABILITIES.as_dict().items() if not applied
            ),
        },
        "voice": {
            "provider": _literal_values(KokoroVoiceSettings, "provider"),
            "language": _literal_values(KokoroVoiceSettings, "language"),
            "presets": _literal_values(KokoroVoiceSettings, "preset"),
            "speed": _bounds(KokoroVoiceSettings, "speed"),
            "selection_status": "provisional: human voice choice is NOT_DONE",
        },
        "captions": {
            "presets": _literal_values(CaptionSettings, "preset"),
            "max_words_per_group": _bounds(CaptionSettings, "max_words_per_group"),
            "max_characters_per_group": _bounds(CaptionSettings, "max_characters_per_group"),
        },
        "assets": {
            "catalog_version": catalog.catalog_version,
            "catalog_sha256": sha256_file(catalog_path),
            "items": sorted(
                (item.model_dump(mode="json") for item in catalog.assets),
                key=lambda item: item["asset_id"],
            ),
        },
        "provenance": {
            "planner_kinds": _values(PlannerKind),
            "prompt_versions": _literal_values(CreativeProvenance, "prompt_version"),
            "source_briefing_pattern": _bounds(CreativeProvenance, "source_briefing")["pattern"],
            "originality_declaration": "must be true",
        },
        "rejected_by_design": [
            "extra fields (extra=forbid)",
            "remote references (http://, https://, file://, data:, javascript:) in text fields",
            "executable payload markers in text fields",
            "asset ids/versions absent from the catalog",
            "components, paths, shell or code of any kind",
        ],
        "known_limitations": [
            "desired_duration_seconds is bounded to 120-180 and the render step enforces the real audio duration in the same range",
            "emphasis/profile/intensity/intent are validated but not applied by the current Kokoro engine (speed only)",
            "human review of voice, narrative, pacing and visuals is NOT_DONE for any generated plan",
        ],
    }
    capabilities["capabilities_sha256"] = stable_hash(capabilities)
    return capabilities


def _bounds_from_plan_scenes() -> dict[str, Any]:
    properties = CreativePlan.model_json_schema()["properties"]["scenes"]
    return {key: properties[key] for key in ("minItems", "maxItems")}


def capabilities_json(project_root: Path) -> str:
    import json

    return json.dumps(build_capabilities(project_root), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
