"""Generation aids derived from the JSON Schema of the real ``CreativePlan`` model.

Nothing here defines a contract. The skeleton shown in the prompt, the schema offered to
providers with structured output and the shapes quoted in correction hints are all
computed from ``CreativePlan.model_json_schema()``. Acceptance is decided by the pydantic
model and the asset catalog; the only addition is the rejection of echoed slot markers.
"""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from typing import Any

from ..capabilities import PLANNER_PROMPT_VERSION
from ..models import CreativePlan, TimingMode

# Markers of an unfilled skeleton slot. A candidate that still contains one is rejected,
# so a model cannot pass validation by echoing the skeleton's free-text placeholders.
PLACEHOLDER_OPEN = "⟦"
PLACEHOLDER_CLOSE = "⟧"

# Generation-only restrictions of the schema sent to providers. Each one narrows what the
# contract already allows; validation is unaffected and manual imports may still use every
# value. The one deliberate relaxation is originality_declaration: forcing ``true`` through
# the decoder would make the system, not the author, produce that claim. Rationale: an LLM cannot know real TTS durations, the product is audio-first, and
# "automatic timing + duration_seconds" was observed in all three real candidates.
GENERATION_TIMING_MODES = tuple(mode.value for mode in TimingMode if mode != TimingMode.MANUAL)
# A scene must fit speech plus safety margins and pauses, or the render refuses to cut speech.
# A real run produced a contract-valid plan with a 12 s ceiling that no scene fitted.
GENERATION_MIN_SCENE_CEILING_SECONDS = 20.0
GENERATION_NARROWINGS = (
    "video.timing.mode excludes 'manual' (durations come from the narrated audio)",
    "scenes[].duration_seconds must be null",
    f"video.timing.max_scene_duration_seconds is at least {GENERATION_MIN_SCENE_CEILING_SECONDS:g}",
)


@lru_cache(maxsize=1)
def _schema() -> dict[str, Any]:
    """Shared read-only copy: building it per validation error made feedback take minutes."""
    return CreativePlan.model_json_schema()


def contract_schema() -> dict[str, Any]:
    return copy.deepcopy(_schema())


def _resolve(node: dict[str, Any], defs: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    name = None
    while "$ref" in node:
        name = node["$ref"].rsplit("/", 1)[-1]
        node = {**defs[name], **{key: value for key, value in node.items() if key != "$ref"}}
    return node, name


def _slot(description: str) -> str:
    return f"{PLACEHOLDER_OPEN}{description}{PLACEHOLDER_CLOSE}"


def _range(node: dict[str, Any], low: str, high: str) -> str:
    if low in node and high in node:
        return f" {node[low]}-{node[high]}"
    if low in node:
        return f" >= {node[low]}"
    if high in node:
        return f" <= {node[high]}"
    return ""


def _skeleton_overrides(briefing_sha256: str | None) -> dict[tuple[str, str], Any]:
    return {
        ("TimingSettings", "mode"): _slot("um de: " + " | ".join(GENERATION_TIMING_MODES)),
        ("TimingSettings", "max_scene_duration_seconds"): _slot(
            f"número {GENERATION_MIN_SCENE_CEILING_SECONDS:g}-"
            f"{_schema()['$defs']['TimingSettings']['properties']['max_scene_duration_seconds']['maximum']:g}, sem aspas"
        ),
        # emphasis is validated but not applied by the current TTS; an empty list is always safe
        ("NarrationDirection", "emphases"): [],
        # an authorial claim: shown as a slot so it is never pre-filled by the system
        ("CreativeProvenance", "originality_declaration"): _slot(
            "booleano: true somente se o texto for original"
        ),
        ("CreativeProvenance", "prompt_version"): PLANNER_PROMPT_VERSION,
        ("CreativeProvenance", "source_briefing"): (
            f"sha256:{briefing_sha256}"
            if briefing_sha256
            else _slot("o valor sha256:… mostrado na ESTRUTURA OBRIGATÓRIA")
        ),
    }


def _skeleton(
    node: dict[str, Any],
    defs: dict[str, Any],
    overrides: dict[tuple[str, str], Any],
    definition: str | None = None,
) -> Any:
    node, name = _resolve(node, defs)
    name = name or definition
    if "const" in node:
        return node["const"]
    if "enum" in node:
        values = node["enum"]
        return values[0] if len(values) == 1 else _slot("um de: " + " | ".join(map(str, values)))
    if "anyOf" in node:
        if any(branch.get("type") == "null" for branch in node["anyOf"]):
            return None
        return _skeleton(node["anyOf"][0], defs, overrides)
    kind = node.get("type")
    if kind == "object":
        return {
            key: copy.deepcopy(overrides[(name, key)])
            if (name, key) in overrides
            else _skeleton(child, defs, overrides)
            for key, child in node.get("properties", {}).items()
        }
    if kind == "array":
        return [_skeleton(node["items"], defs, overrides)]
    if kind == "string":
        description = "texto" + _range(node, "minLength", "maxLength") + (
            " caracteres" if "minLength" in node or "maxLength" in node else ""
        )
        if "pattern" in node:
            description = f"texto no formato {node['pattern']}"
        return _slot(description)
    if kind in {"integer", "number"}:
        label = "número inteiro" if kind == "integer" else "número"
        return _slot(f"{label}{_range(node, 'minimum', 'maximum')}, sem aspas")
    if kind == "boolean":
        return _slot("booleano")
    return None


def plan_skeleton(briefing_sha256: str) -> dict[str, Any]:
    """A complete structural example: every property of the contract, values as slots."""
    schema = _schema()
    return _skeleton(schema, schema["$defs"], _skeleton_overrides(briefing_sha256))


def _strict(node: Any) -> Any:
    """Mechanical rewrite for strict structured output: all properties required, closed objects."""
    if isinstance(node, list):
        return [_strict(item) for item in node]
    if not isinstance(node, dict):
        return node
    result: dict[str, Any] = {}
    for key, value in node.items():
        if key in {"title", "default"}:  # annotations only (property names are handled below)
            continue
        if key in {"properties", "$defs"}:
            result[key] = {name: _strict(child) for name, child in value.items()}
        elif key == "const":
            result["enum"] = [value]
        else:
            result[key] = _strict(value)
    if "properties" in result:
        result["required"] = list(result["properties"])
        result["additionalProperties"] = False
    return result


def provider_schema() -> dict[str, Any]:
    """Schema sent as ``response_format.json_schema``; stricter than the contract, never looser."""
    schema = _strict(contract_schema())
    definitions = schema["$defs"]
    definitions["TimingSettings"]["properties"]["mode"] = {
        "type": "string",
        "enum": list(GENERATION_TIMING_MODES),
    }
    definitions["TimingSettings"]["properties"]["max_scene_duration_seconds"]["minimum"] = (
        GENERATION_MIN_SCENE_CEILING_SECONDS
    )
    definitions["CreativeScene"]["properties"]["duration_seconds"] = {"type": "null"}
    # plain boolean: local validation still requires true, but the decoder must not force it
    definitions["CreativeProvenance"]["properties"]["originality_declaration"] = {"type": "boolean"}
    del definitions["TimingMode"]  # unreferenced after the replacement above
    return schema


def schema_node(location: tuple[Any, ...]) -> tuple[dict[str, Any] | None, str | None]:
    """The contract schema node at a validation-error location, or ``(None, None)``."""
    schema = _schema()
    defs = schema["$defs"]
    node, name = _resolve(schema, defs)
    for part in location:
        if "anyOf" in node:
            node, name = _resolve(
                next(branch for branch in node["anyOf"] if branch.get("type") != "null"), defs
            )
        if isinstance(part, int) or part == "*":
            if "items" not in node:
                return None, None
            node, name = _resolve(node["items"], defs)
        else:
            children = node.get("properties", {})
            if part not in children:
                return None, None
            node, name = _resolve(children[part], defs)
    return node, name


@lru_cache(maxsize=256)
def expected_shape(location: tuple[Any, ...]) -> str | None:
    """Compact skeleton of the value expected at ``location`` (schema-derived, no input)."""
    node, name = schema_node(location)
    if node is None:
        return None
    defs = _schema()["$defs"]
    overrides = _skeleton_overrides(None)
    # a field-level override (e.g. originality_declaration) applies when that field is asked for
    _, parent = schema_node(location[:-1]) if location else (None, None)
    if location and (parent, location[-1]) in overrides:
        shape: Any = overrides[(parent, location[-1])]
        prefix = ""
    elif "anyOf" in node and any(branch.get("type") == "null" for branch in node["anyOf"]):
        shape = _skeleton(node["anyOf"][0], defs, overrides)
        prefix = "null ou "
    else:
        shape = _skeleton(node, defs, overrides, name)
        prefix = ""
    return prefix + json.dumps(shape, ensure_ascii=False, separators=(",", ":"))


def allowed_fields(location: tuple[Any, ...]) -> list[str]:
    node, _ = schema_node(location)
    return list(node.get("properties", {})) if node else []


@lru_cache(maxsize=1)
def _field_index() -> dict[str, list[str]]:
    schema = _schema()
    defs = schema["$defs"]
    found: dict[str, list[str]] = {}

    def walk(node: dict[str, Any], path: tuple[str, ...]) -> None:
        node, _ = _resolve(node, defs)
        for branch in node.get("anyOf", []):
            if branch.get("type") != "null":
                walk(branch, path)
        if "items" in node:
            walk(node["items"], (*path, "*"))
        for key, child in node.get("properties", {}).items():
            found.setdefault(key, []).append(".".join((*path, key)))
            walk(child, (*path, key))

    walk(schema, ())
    return found


def paths_of_field(name: str) -> list[str]:
    """Every place of the contract where a property called ``name`` exists."""
    return list(_field_index().get(name, ()))
