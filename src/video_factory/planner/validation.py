from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..models import CreativePlan, PlannerKind
from ..narration import PROFILE_SPEEDS
from ..pipeline_mvp2a import load_asset_catalog
from .base import (
    MAX_CANDIDATE_BYTES,
    MAX_ERROR_MESSAGE_CHARS,
    MAX_REPORTED_ERRORS,
    PlannerError,
)

# Heuristic calibrated on fixtures/mvp2a-first-story.json (suspense profile, pf_dora):
# 360 narrated words rendered to 165.952 s at effective speed 0.88 (EVIDENCE.md).
# It is an ADVISORY estimate used for warnings only; the real duration is only known
# after TTS in the render step, which enforces 120-180 s independently.
CALIBRATION_SECONDS_PER_WORD = 165.952 / 360
CALIBRATION_EFFECTIVE_SPEED = 0.88
DURATION_BOUNDS = (120.0, 180.0)

_FENCE = re.compile(r"\A\s*```[A-Za-z0-9_-]*\s*\n(?P<body>.*)\n\s*```\s*\Z", re.DOTALL)


class CandidateFormatError(PlannerError):
    def __init__(self, message: str):
        super().__init__(message)
        self.errors = [{"loc": "$", "msg": message}]


@dataclass
class Parsed:
    data: dict[str, Any]
    normalizations: list[str] = field(default_factory=list)


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-finite number {name} is not valid JSON")


def parse_candidate(text: str) -> Parsed:
    """Parse untrusted text as one strict JSON object. Never evaluates anything."""
    if len(text.encode("utf-8")) > MAX_CANDIDATE_BYTES:
        raise CandidateFormatError(f"candidate exceeds {MAX_CANDIDATE_BYTES} bytes")
    normalizations: list[str] = []
    body = text
    fenced = _FENCE.match(text)
    if fenced:
        body = fenced.group("body")
        normalizations.append("stripped_markdown_fence")
    try:
        data = json.loads(
            body, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant
        )
    except (ValueError, RecursionError) as error:
        raise CandidateFormatError(f"candidate is not strict JSON: {str(error)[:160]}") from error
    if not isinstance(data, dict):
        raise CandidateFormatError("candidate must be a single JSON object")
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
    changes = []
    for key, value in wanted.items():
        if metadata.get(key) != value:
            declared = metadata.get(key)
            # Untrusted value: record a bounded, string-only trace of what was replaced.
            trace = declared[:120] if isinstance(declared, str) else f"<{type(declared).__name__}>"
            changes.append({"field": f"metadata.{key}", "declared": trace, "stamped": value})
            metadata[key] = value
    return changes


def summarize_errors(error: ValidationError) -> list[dict[str, str]]:
    """Bounded error list without echoing offending input values."""
    items = []
    for item in error.errors(include_input=False, include_url=False, include_context=False):
        loc = ".".join(str(part) for part in item["loc"]) or "$"
        items.append({"loc": loc[:120], "msg": str(item["msg"])[:MAX_ERROR_MESSAGE_CHARS]})
        if len(items) == MAX_REPORTED_ERRORS:
            break
    return items


def estimate_duration(plan: CreativePlan) -> dict[str, Any]:
    direction = plan.video.narration_direction
    speed = direction.desired_speed or round(plan.voice.speed * PROFILE_SPEEDS[direction.profile], 6)
    scale = CALIBRATION_EFFECTIVE_SPEED / speed
    words = sum(len(scene.narration.split()) for scene in plan.scenes)
    estimate = round(words * CALIBRATION_SECONDS_PER_WORD * scale, 1)
    per_scene = [
        round(len(scene.narration.split()) * CALIBRATION_SECONDS_PER_WORD * scale, 1)
        for scene in plan.scenes
    ]
    return {
        "basis": "heuristic calibrated on mvp2a-first-story; not a measurement",
        "word_count": words,
        "estimated_seconds": estimate,
        "per_scene_seconds": per_scene,
        "scene_ceiling_seconds": plan.video.timing.max_scene_duration_seconds,
    }


def advisory_warnings(plan: CreativePlan, estimate: dict[str, Any]) -> list[str]:
    warnings = []
    low, high = DURATION_BOUNDS
    total = estimate["estimated_seconds"]
    if not low <= total <= high:
        warnings.append(
            f"estimated narration duration {total}s is outside {low:.0f}-{high:.0f}s; "
            "the render step will reject the real duration if it stays outside that range"
        )
    declared = plan.project.desired_duration_seconds
    if abs(total - declared) > 0.25 * declared:
        warnings.append(
            f"estimated duration {total}s differs by more than 25% from desired_duration_seconds={declared}"
        )
    ceiling = estimate["scene_ceiling_seconds"]
    for scene, seconds in zip(plan.scenes, estimate["per_scene_seconds"], strict=True):
        if seconds > ceiling:
            warnings.append(
                f"{scene.scene_id}: estimated {seconds}s exceeds max_scene_duration_seconds={ceiling}"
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
    """Strict model validation + catalog resolution. Raises ValidationError/RuntimeError."""
    plan = CreativePlan.model_validate(data)
    load_asset_catalog(project_root.resolve(), plan)
    estimate = estimate_duration(plan)
    return Validated(plan, estimate, advisory_warnings(plan, estimate))
