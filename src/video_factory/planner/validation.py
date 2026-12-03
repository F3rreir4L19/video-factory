from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..models import CreativePlan, PlannerKind, TimingMode
from ..narration import PROFILE_NARRATIVE_PAUSES, PROFILE_SPEEDS
from ..pipeline_mvp2a import load_asset_catalog
from .base import (
    MAX_CANDIDATE_BYTES,
    PlannerError,
)
from .feedback import diagnose, find_placeholders

# ADVISORY heuristic, calibrated on two measured Kokoro runs (pf_dora, suspense, speed 0.88):
#   fixtures/mvp2a-first-story.json  2202 chars -> 144.57 s raw speech -> 165.952 s final video
#   docs/mvp2b/demo/candidate.json   2072 chars -> 132.95 s raw speech
# Speech time tracks characters (2.3% apart between the two) far better than words (11.8%).
# The per-scene overhead (lead/trail safety, pauses, overlaps) was taken from the fixture's
# final video: (165.952 - 144.57) / 14 scenes (used only for the prompt's character target;
# estimates use each plan's own margins). Two data points are weak evidence; this only
# produces warnings. The real duration is known after TTS in the render step, which enforces
# 120-180 s independently.
CALIBRATION_SECONDS_PER_CHAR = (144.57 / 2202 + 132.95 / 2072) / 2
CALIBRATION_SCENE_OVERHEAD_SECONDS = (165.952 - 144.57) / 14
CALIBRATION_EFFECTIVE_SPEED = 0.88
DURATION_BOUNDS = (120.0, 180.0)



class CandidateFormatError(PlannerError):
    def __init__(self, message: str, errors: list[dict[str, str]] | None = None):
        super().__init__(message)
        self.errors = errors or [{"loc": "$", "msg": message}]


@dataclass
class Parsed:
    data: dict[str, Any]
    normalizations: list[str] = field(default_factory=list)


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in a JSON object")
        result[key] = value
    return result


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-finite number {name} is not valid JSON")


def _strip_single_fence(text: str) -> str | None:
    """Linear-time removal of one surrounding ``` fence (no regex: avoids ReDoS)."""
    lines = text.strip().splitlines()
    if len(lines) < 3 or not lines[0].startswith("```") or lines[-1].strip() != "```":
        return None
    if lines[0][3:].strip().replace("-", "").replace("_", "").isalnum() or lines[0].strip() == "```":
        return "\n".join(lines[1:-1])
    return None


def parse_candidate(text: str) -> Parsed:
    """Parse untrusted text as one strict JSON object. Never evaluates anything."""
    if len(text.encode("utf-8")) > MAX_CANDIDATE_BYTES:
        raise CandidateFormatError(f"candidate exceeds {MAX_CANDIDATE_BYTES} bytes")
    normalizations: list[str] = []
    body = text
    stripped = _strip_single_fence(text)
    if stripped is not None:
        body = stripped
        normalizations.append("stripped_markdown_fence")
    try:
        data = json.loads(
            body, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant
        )
    except (ValueError, RecursionError) as error:
        raise CandidateFormatError(f"candidate is not strict JSON: {str(error)[:160]}") from error
    if not isinstance(data, dict):
        raise CandidateFormatError("candidate must be a single JSON object")
    try:  # \ud800-style escapes parse, but cannot be written to any artifact
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    except UnicodeError:
        raise CandidateFormatError("candidate contains invalid unicode (lone surrogate)") from None
    except (ValueError, RecursionError):
        raise CandidateFormatError("candidate is nested too deeply") from None
    return Parsed(data, normalizations)


def stamp_provenance(
    data: dict[str, Any],
    *,
    briefing_sha256: str,
    prompt_version: str,
    created_date: str,
    automatic_planner: tuple[str, str] | None,
) -> list[dict[str, Any]]:
    """Overwrite provenance facts the system itself knows; return what changed.

    ``originality_declaration`` is an authorial claim and is never set here.
    For manual imports the candidate's own planner/version/date are kept (self-declared).
    """
    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        return []
    wanted: dict[str, Any] = {
        "source_briefing": f"sha256:{briefing_sha256}",
        "prompt_version": prompt_version,
    }
    if automatic_planner is not None:
        wanted["planner"], wanted["planner_version"] = automatic_planner
        wanted["created_date"] = created_date
    elif metadata.get("planner") == PlannerKind.OPENAI_COMPATIBLE.value:
        # Reserved for the adapter: an imported file must not claim an LLM adapter ran.
        wanted["planner"] = PlannerKind.MANUAL_ASSISTED.value
    changes = []
    for key, value in wanted.items():
        if metadata.get(key) != value:
            declared = metadata.get(key)
            # Untrusted value: record a bounded, string-only trace of what was replaced.
            trace = declared[:120] if isinstance(declared, str) else f"<{type(declared).__name__}>"
            changes.append({"field": f"metadata.{key}", "declared": trace, "stamped": value})
            metadata[key] = value
    return changes


def estimate_duration(plan: CreativePlan) -> dict[str, Any]:
    """Speech is estimated from characters; margins and pauses are the plan's own values.

    Spans follow ``timing.resolve_timeline``: speech plus safety margins and pauses, never
    below the minimum; in manual mode, the declared duration minus the outgoing transition.
    The total adds what the audio-first retime appends: the last scene's lead plus the offset.
    """
    timing = plan.video.timing
    speech: list[float] = []
    spans: list[float] = []
    required: list[float] = []
    lead = 0.0
    for index, scene in enumerate(plan.scenes):
        direction = scene.narration_direction or plan.video.narration_direction
        speed = direction.desired_speed or round(plan.voice.speed * PROFILE_SPEEDS[direction.profile], 6)
        seconds = len(scene.narration) * CALIBRATION_SECONDS_PER_CHAR * CALIBRATION_EFFECTIVE_SPEED / speed
        narrative_before, narrative_after = (
            PROFILE_NARRATIVE_PAUSES[direction.profile] if timing.mode == TimingMode.NARRATIVE else (0.0, 0.0)
        )
        lead = timing.leading_safety_seconds + direction.pause_before_seconds + narrative_before
        needed = lead + seconds + timing.trailing_safety_seconds + direction.pause_after_seconds + narrative_after
        if timing.mode == TimingMode.MANUAL:
            transition = scene.transition or plan.video.default_transition
            outgoing = 0.0 if index == len(plan.scenes) - 1 else transition.duration_seconds
            span = scene.duration_seconds - outgoing
        else:
            span = max(needed, timing.min_scene_duration_seconds)
        speech.append(round(seconds, 1))
        required.append(round(needed, 1))
        spans.append(round(span, 1))
    retime_tail = lead - plan.video.visual_offset_frames / plan.video.fps
    return {
        "basis": "speech estimated from characters (calibrated on two Kokoro runs) plus the plan's margins, pauses and audio-first retime; not a measurement",
        "word_count": sum(len(scene.narration.split()) for scene in plan.scenes),
        "character_count": sum(len(scene.narration) for scene in plan.scenes),
        "estimated_seconds": round(sum(spans) + retime_tail, 1),
        "per_scene_seconds": speech,
        "per_scene_span_seconds": spans,
        "per_scene_required_seconds": required,
        "scene_ceiling_seconds": timing.max_scene_duration_seconds,
    }


def advisory_warnings(plan: CreativePlan, estimate: dict[str, Any]) -> list[str]:
    warnings = []
    low, high = DURATION_BOUNDS
    total = estimate["estimated_seconds"]
    if not low <= total <= high:
        warnings.append(
            f"estimated video duration {total}s is outside {low:.0f}-{high:.0f}s; "
            "the render step will reject the real duration if it stays outside that range"
        )
    declared = plan.project.desired_duration_seconds
    if abs(total - declared) > 0.25 * declared:
        warnings.append(
            f"estimated duration {total}s differs by more than 25% from desired_duration_seconds={declared}"
        )
    ceiling = estimate["scene_ceiling_seconds"]
    manual = plan.video.timing.mode == TimingMode.MANUAL
    for scene, needed, span in zip(
        plan.scenes, estimate["per_scene_required_seconds"], estimate["per_scene_span_seconds"], strict=True
    ):
        limit = span if manual else ceiling
        if needed > limit:
            name = "the manual span" if manual else "max_scene_duration_seconds"
            warnings.append(
                f"{scene.scene_id}: estimated {needed}s of speech, margins and pauses exceeds "
                f"{name}={limit}; the render step refuses to cut speech"
            )
    if plan.metadata.planner == PlannerKind.OPENAI_COMPATIBLE:
        warnings.append("generated by an LLM adapter: human review of the whole plan is mandatory")
    return warnings


@dataclass
class Validated:
    plan: CreativePlan
    estimate: dict[str, Any]
    warnings: list[str]


def validate_plan_data(project_root: Path, data: dict[str, Any]) -> Validated:
    """Strict model validation + catalog resolution. Nothing is repaired or filled in.

    Raises ValidationError, RuntimeError (catalog) or CandidateFormatError (the candidate
    still contains prompt-skeleton placeholders).
    """
    plan = CreativePlan.model_validate(data)
    load_asset_catalog(project_root.resolve(), plan)
    if find_placeholders(data):
        errors = diagnose(data, None)
        raise CandidateFormatError("candidate contains unfilled template placeholders", errors)
    estimate = estimate_duration(plan)
    return Validated(plan, estimate, advisory_warnings(plan, estimate))
