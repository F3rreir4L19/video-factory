"""Turns a rejected candidate into bounded, actionable correction feedback.

Nothing here can accept, repair or modify a candidate. ``find_placeholders`` is also used
by validation to *reject* echoed skeleton slots; everything else only explains a rejection.
Messages and hints are built from the contract. Candidate values are not echoed; unknown
key names appear in ``loc`` only when they look like plain identifiers.
"""

from __future__ import annotations

import re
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
# The contract nests six levels at most; hostile candidates nest thousands.
_MAX_SEARCH_DEPTH = 8
_MAX_PLACEHOLDERS = 100
# Above these sizes the structural errors already reject the candidate; skip the extra work.
_MAX_CHECKED_SCENES = 24
_MAX_CHECKED_EMPHASES = 8
_PLAIN_KEY = re.compile(r"[A-Za-z0-9_*]{1,40}")
_SHAPE_KINDS = frozenset({"missing", "model_type", "dict_type", "list_type", "string_pattern_mismatch"})


@dataclass(frozen=True)
class _Finding:
    location: tuple[Any, ...]
    message: str
    hint: str | None = None
    #: pydantic error type; structural hints are derived from it only for reported groups
    kind: str | None = None


def _indices(values: list[int]) -> str:
    shown = ",".join(str(value) for value in values[:_MAX_LISTED_INDICES])
    return shown + (",…" if len(values) > _MAX_LISTED_INDICES else "")


def _unlink(link: tuple[Any, Any] | None) -> tuple[Any, ...]:
    parts = []
    while link is not None:
        part, link = link
        parts.append(part)
    return tuple(reversed(parts))


def find_placeholders(data: Any) -> list[tuple[Any, ...]]:
    """Locations of strings that still carry a skeleton slot marker.

    Iterative, depth-bounded, and with parent-linked paths: copying the ancestor path for
    every child costs depth x width memory on a hostile candidate.
    """
    found: list[tuple[Any, ...]] = []
    stack: list[tuple[tuple[Any, Any] | None, Any, int]] = [(None, data, 0)]
    while stack and len(found) < _MAX_PLACEHOLDERS:
        link, value, depth = stack.pop()
        if isinstance(value, str):
            if PLACEHOLDER_OPEN in value or PLACEHOLDER_CLOSE in value:
                found.append(_unlink(link))
        elif depth < _MAX_SEARCH_DEPTH and isinstance(value, (dict, list)):
            children = value.items() if isinstance(value, dict) else enumerate(value)
            stack.extend(((key, link), child, depth + 1) for key, child in reversed(list(children)))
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


def _emphasis_message(direction: Any, narration: Any) -> str | None:
    emphases = _mapping(direction).get("emphases")
    if not isinstance(emphases, list) or not isinstance(narration, str):
        return None
    if len(emphases) > _MAX_CHECKED_EMPHASES or not all(isinstance(item, dict) for item in emphases):
        return None
    ranges = [(item.get("start_word_index"), item.get("end_word_index")) for item in emphases]
    # the rule assumes field-valid spans; invalid ones are already structural errors
    if not all(type(a) is int and type(b) is int and 0 <= a <= b for a, b in ranges):
        return None
    return emphasis_violation(ranges, len(narration.split()))


def _emphasis_findings(scenes: list[Any], default_direction: Any) -> list[_Finding]:
    if len(scenes) > _MAX_CHECKED_SCENES:
        return []
    findings: list[_Finding] = []
    inherited: dict[str, list[int]] = {}
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        own = scene.get("narration_direction")
        message = _emphasis_message(default_direction if own is None else own, scene.get("narration"))
        if message is None:
            continue
        if own is None:
            inherited.setdefault(message, []).append(index)
        else:
            findings.append(
                _Finding(("scenes", index, "narration_direction", "emphases"), message, "prefira emphases=[]")
            )
    for message, affected in inherited.items():
        findings.append(
            _Finding(
                ("video", "narration_direction", "emphases"),
                message,
                f"o padrão de video é herdado pelas cenas {_indices(affected)}; prefira emphases=[]",
            )
        )
    return findings


def cross_field_findings(data: Any) -> list[_Finding]:
    """Evaluate the model's cross-field invariants on raw data.

    The model validator only runs once every field is structurally valid and stops at the
    first violation, which hid problems from the previous correction rounds. Each rule is
    evaluated here whenever its own inputs are well-typed.
    """
    root = _mapping(data)
    scenes = root.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return []
    video = _mapping(root.get("video"))
    objects = [(index, scene) for index, scene in enumerate(scenes) if isinstance(scene, dict)]
    complete = len(objects) == len(scenes)
    findings: list[_Finding] = []

    ids = [scene.get("scene_id") for _, scene in objects]
    if complete and all(isinstance(item, str) for item in ids) and (message := scene_id_violation(ids)):
        findings.append(_Finding(("scenes", "*", "scene_id"), message, "use scene-01, scene-02, … na ordem"))

    roles = [scene.get("narrative_role") for _, scene in objects]
    if complete and all(isinstance(item, str) for item in roles):
        if message := narrative_roles_violation(set(roles)):
            missing = sorted(role.value for role in REQUIRED_NARRATIVE_ROLES - set(roles))
            findings.append(_Finding(("scenes", "*", "narrative_role"), message, "faltam: " + ", ".join(missing)))

    narrations = [scene.get("narration") for _, scene in objects]
    full_script = _mapping(root.get("project")).get("full_script")
    if complete and isinstance(full_script, str) and all(isinstance(item, str) for item in narrations):
        if message := full_script_violation(full_script, narrations):
            findings.append(
                _Finding(
                    ("project", "full_script"),
                    message,
                    "copie as narrações das cenas, na ordem, unidas por \\n\\n",
                )
            )

    mode = _mapping(video.get("timing")).get("mode")
    with_duration = [index for index, scene in objects if scene.get("duration_seconds") is not None]
    if isinstance(mode, str) and mode in {item.value for item in TimingMode}:
        if message := timing_duration_violation(mode, [scene.get("duration_seconds") for _, scene in objects]):
            if mode == TimingMode.MANUAL:
                affected = [index for index, scene in objects if scene.get("duration_seconds") is None]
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

    return findings + _emphasis_findings(scenes, video.get("narration_direction"))


def _structural_hint(location: tuple[Any, ...], kind: str) -> str | None:
    if location == ("metadata", "originality_declaration"):
        return (
            "é uma afirmação do autor: só declare true se o texto for original; "
            "se não for, reescreva a história como texto original"
        )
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
    if kind in _SHAPE_KINDS:
        shape = expected_shape(location)
        return f"formato esperado: {shape}" if shape else None
    return None


def _generalized(location: tuple[Any, ...]) -> tuple[Any, ...]:
    return tuple("*" if isinstance(part, int) else part for part in location)


def _text(location: tuple[Any, ...]) -> str:
    # unknown key names come from the candidate: never let free text into the feedback
    parts = [
        str(part) if isinstance(part, int) or _PLAIN_KEY.fullmatch(part) else "<chave inválida>"
        for part in location
    ]
    return (".".join(parts) or "$")[:_LOC_CHARS]


def _group(findings: list[_Finding]) -> list[list[_Finding]]:
    """One group per (location pattern, message): twelve identical scene errors stay one."""
    groups: dict[tuple[tuple[Any, ...], str], list[_Finding]] = {}
    for finding in findings:
        groups.setdefault((_generalized(finding.location), finding.message), []).append(finding)
    return list(groups.values())


def _render(members: list[_Finding]) -> dict[str, str]:
    first = members[0]
    location, hint = first.location, first.hint
    if hint is None and first.kind is not None:
        hint = _structural_hint(first.location, first.kind)
    if len(members) > 1:
        location = _generalized(first.location)
        scenes = sorted(
            {index for member in members
             if (index := next((p for p in member.location if isinstance(p, int)), None)) is not None}
        )
        note = f"{len(members)} ocorrências" + (f"; índices: {_indices(scenes)}" if scenes else "")
        hint = f"{note}; {hint}" if hint else note
    item = {"loc": _text(location), "msg": first.message[:MAX_ERROR_MESSAGE_CHARS]}
    if hint:
        # a shape cut in half would mislead more than a pointer to the full structure
        item["hint"] = hint if len(hint) <= MAX_HINT_CHARS else "veja a ESTRUTURA OBRIGATÓRIA"
    return item


def diagnose(data: Any, error: ValidationError | None) -> list[dict[str, str]]:
    """Structural errors, cross-field invariants and leftover placeholders, grouped and bounded."""
    cross = cross_field_findings(data) if data is not None else []
    cross_messages = {f"Value error, {item.message}" for item in cross}
    structural: list[_Finding] = []
    if error is not None:
        for item in error.errors(include_input=False, include_url=False, include_context=False):
            location = tuple(item["loc"])
            message = str(item["msg"])
            if not location and message in cross_messages:
                continue  # the same invariant, already reported with its exact location
            structural.append(_Finding(location, message, kind=item["type"]))
    # invariants first: they are few and must never fall off the end of a bounded list
    leftovers = placeholder_findings(data) if data is not None else []
    groups = _group([*cross, *leftovers]) + _group(structural)
    omitted = 0
    if len(groups) > MAX_REPORTED_ERRORS:
        omitted = len(groups) - (MAX_REPORTED_ERRORS - 1)
        groups = groups[: MAX_REPORTED_ERRORS - 1]
    items = [_render(members) for members in groups]  # hints are built only for what is reported
    if omitted:
        items.append({"loc": "$", "msg": f"{omitted} more error group(s) omitted"})
    return items
