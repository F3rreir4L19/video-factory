"""Turns a rejected candidate into bounded, actionable correction feedback.

Diagnostics only: this module is consulted *after* the strict validation has already
rejected a candidate. It cannot accept, repair or modify anything. Messages and hints are
built from the contract; values found in the candidate are never echoed back.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from ..models import (
    REQUIRED_NARRATIVE_ROLES,
    TimingMode,
    emphasis_violation,
    full_script_violation,
    narrative_roles_violation,
    scene_id_violation,
    timing_duration_violation,
)
from .base import MAX_ERROR_MESSAGE_CHARS, MAX_HINT_CHARS, MAX_REPORTED_ERRORS
from .structure import (
    PLACEHOLDER_CLOSE,
    PLACEHOLDER_OPEN,
    allowed_fields,
    expected_shape,
    paths_of_field,
)

_LOC_CHARS = 120
_MAX_LISTED_INDICES = 24


@dataclass(frozen=True)
class _Finding:
    location: tuple[Any, ...]
    message: str
    hint: str | None = None


def _indices(values: list[int]) -> str:
    shown = ",".join(str(value) for value in values[:_MAX_LISTED_INDICES])
    return shown + (",…" if len(values) > _MAX_LISTED_INDICES else "")


def find_placeholders(data: Any) -> list[tuple[Any, ...]]:
    """Locations of strings that still carry a skeleton slot marker (iterative walk)."""
    found: list[tuple[Any, ...]] = []
    stack: list[tuple[tuple[Any, ...], Any]] = [((), data)]
    while stack:
        location, value = stack.pop()
        if isinstance(value, str):
            if PLACEHOLDER_OPEN in value or PLACEHOLDER_CLOSE in value:
                found.append(location)
        elif isinstance(value, dict):
            stack.extend(((*location, key), child) for key, child in reversed(list(value.items())))
        elif isinstance(value, list):
            stack.extend(((*location, index), child) for index, child in reversed(list(enumerate(value))))
    return found


def placeholder_findings(data: Any) -> list[_Finding]:
    return [
        _Finding(
            location,
            "unfilled template placeholder",
            f"substitua o marcador {PLACEHOLDER_OPEN}…{PLACEHOLDER_CLOSE} por um valor real",
        )
        for location in find_placeholders(data)
    ]


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def cross_field_findings(data: Any) -> list[_Finding]:
    """Evaluate the model's cross-field invariants on raw data.

    The model validator only runs once every field is structurally valid and stops at the
    first violation, which hid problems from the previous correction rounds. Each rule is
    evaluated here whenever its own inputs are well-typed.
    """
    root = _mapping(data)
    scenes = root.get("scenes")
    if not isinstance(scenes, list) or not scenes or not all(isinstance(item, dict) for item in scenes):
        return []
    video = _mapping(root.get("video"))
    findings: list[_Finding] = []

    ids = [scene.get("scene_id") for scene in scenes]
    if all(isinstance(item, str) for item in ids) and (message := scene_id_violation(ids)):
        findings.append(_Finding(("scenes", "*", "scene_id"), message, "use scene-01, scene-02, … na ordem"))

    roles = [scene.get("narrative_role") for scene in scenes]
    if all(isinstance(item, str) for item in roles) and (message := narrative_roles_violation(set(roles))):
        missing = sorted(role.value for role in REQUIRED_NARRATIVE_ROLES - set(roles))
        findings.append(_Finding(("scenes", "*", "narrative_role"), message, "faltam: " + ", ".join(missing)))

    narrations = [scene.get("narration") for scene in scenes]
    full_script = _mapping(root.get("project")).get("full_script")
    if all(isinstance(item, str) for item in narrations) and isinstance(full_script, str):
        if message := full_script_violation(full_script, narrations):
            findings.append(
                _Finding(
                    ("project", "full_script"),
                    message,
                    "copie as narrações das cenas, na ordem, unidas por \\n\\n",
                )
            )

    mode = _mapping(video.get("timing")).get("mode")
    durations = [scene.get("duration_seconds") for scene in scenes]
    with_duration = [index for index, value in enumerate(durations) if value is not None]
    if isinstance(mode, str) and mode in {item.value for item in TimingMode}:
        if message := timing_duration_violation(mode, durations):
            if mode == TimingMode.MANUAL:
                affected = [index for index, value in enumerate(durations) if value is None]
                hint = "no modo manual toda cena precisa de duration_seconds"
            else:
                affected = with_duration
                hint = (
                    "defina duration_seconds=null em todas as cenas: a duração vem do áudio "
                    "(só video.timing.mode=manual aceita durações)"
                )
            findings.append(
                _Finding(("scenes", "*", "duration_seconds"), message, f"{hint}; índices: {_indices(affected)}")
            )
    elif with_duration:
        findings.append(
            _Finding(
                ("scenes", "*", "duration_seconds"),
                "duration_seconds is only accepted in manual timing mode",
                "video.timing.mode está ausente ou inválido; com narrative ou automatic use "
                f"duration_seconds=null; índices com valor: {_indices(with_duration)}",
            )
        )

    default_direction = video.get("narration_direction")
    for index, scene in enumerate(scenes):
        direction = _mapping(scene.get("narration_direction") or default_direction)
        emphases = direction.get("emphases")
        narration = scene.get("narration")
        if not isinstance(emphases, list) or not isinstance(narration, str):
            continue
        ranges = [
            (item.get("start_word_index"), item.get("end_word_index"))
            for item in emphases
            if isinstance(item, dict)
        ]
        if not all(type(start) is int and type(end) is int for start, end in ranges):
            continue
        if message := emphasis_violation(ranges, len(narration.split())):
            findings.append(
                _Finding(("scenes", index, "narration_direction", "emphases"), message, "prefira emphases=[]")
            )
    return findings


def _structural_hint(location: tuple[Any, ...], kind: str) -> str | None:
    if kind == "extra_forbidden":
        parent, name = location[:-1], location[-1]
        parts = []
        fields = allowed_fields(parent)
        if fields:
            where = ".".join("*" if isinstance(item, int) else str(item) for item in parent) or "raiz"
            parts.append(f"remova; campos permitidos em {where}: {', '.join(fields)}")
        elsewhere = paths_of_field(name) if isinstance(name, str) else []
        if elsewhere:  # only fires for names that are real contract fields
            parts.append(f"'{name}' pertence a: {', '.join(elsewhere[:4])}")
        return "; ".join(parts) or None
    if kind in {"missing", "model_type", "dict_type", "list_type", "string_pattern_mismatch"}:
        shape = expected_shape(location)
        return f"formato esperado: {shape}" if shape else None
    return None


def _generalized(location: tuple[Any, ...]) -> tuple[Any, ...]:
    return tuple("*" if isinstance(part, int) else part for part in location)


def _text(location: tuple[Any, ...]) -> str:
    return (".".join(str(part) for part in location) or "$")[:_LOC_CHARS]


def _render(location: tuple[Any, ...], message: str, hint: str | None) -> dict[str, str]:
    item = {"loc": _text(location), "msg": message[:MAX_ERROR_MESSAGE_CHARS]}
    if hint:
        item["hint"] = hint[:MAX_HINT_CHARS]
    return item


def _grouped(findings: list[tuple[_Finding, str]]) -> list[dict[str, str]]:
    """One entry per (location pattern, message): twelve identical scene errors stay one."""
    groups: dict[tuple[tuple[Any, ...], str], list[_Finding]] = {}
    for finding, _ in findings:
        groups.setdefault((_generalized(finding.location), finding.message), []).append(finding)
    items = []
    for (pattern, message), members in groups.items():
        first = members[0]
        if len(members) == 1:
            items.append(_render(first.location, message, first.hint))
            continue
        scenes = sorted(
            {next(part for part in member.location if isinstance(part, int))
             for member in members if any(isinstance(part, int) for part in member.location)}
        )
        note = f"{len(members)} ocorrências; índices: {_indices(scenes)}"
        items.append(_render(pattern, message, f"{note}; {first.hint}" if first.hint else note))
    return items


def diagnose(data: Any, error: ValidationError | None) -> list[dict[str, str]]:
    """Structural errors, cross-field invariants and leftover placeholders, grouped and bounded."""
    structural: list[tuple[_Finding, str]] = []
    cross = cross_field_findings(data) if data is not None else []
    cross_messages = {f"Value error, {item.message}" for item in cross}
    if error is not None:
        for item in error.errors(include_input=False, include_url=False, include_context=False):
            location = tuple(item["loc"])
            message = str(item["msg"])
            if not location and message in cross_messages:
                continue  # the same invariant, already reported with its exact location
            structural.append(
                (_Finding(location, message, _structural_hint(location, item["type"])), item["type"])
            )
    # invariants first: they are few and must never fall off the end of a bounded list
    leftovers = placeholder_findings(data) if data is not None else []
    items = _grouped([(finding, "") for finding in [*cross, *leftovers]]) + _grouped(structural)
    if len(items) > MAX_REPORTED_ERRORS:
        omitted = len(items) - (MAX_REPORTED_ERRORS - 1)
        items = items[: MAX_REPORTED_ERRORS - 1]
        items.append({"loc": "$", "msg": f"{omitted} more error group(s) omitted"})
    return items
