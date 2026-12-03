#!/usr/bin/env python
"""MVP2-B-R2: offline replay of the three real Nemotron candidates. No network, no provider.

Reads the preserved originals (never writes next to them), re-runs the strict validation,
renders the R2 correction feedback, and answers two questions with data:

* which problems were hidden from the model during the real run;
* would filling contract constants deterministically have rescued any candidate.

The "probes" modify a candidate in memory to expose masked errors. Their input is
hand-made, so their outcome is NOT an LLM-validated plan and no plan is ever written.

Usage: .venv/bin/python scripts/mvp2b-r2-replay.py [--output docs/mvp2b/r2/evidence]
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from video_factory.capabilities import PLANNER_PROMPT_VERSION, build_capabilities
from video_factory.planner.feedback import diagnose
from video_factory.planner.prompt import PROMPT_REVISION, build_prompt, correction_prompt
from video_factory.planner.structure import GENERATION_NARROWINGS, contract_schema
from video_factory.planner.validation import parse_candidate, stamp_provenance, validate_plan_data

ROOT = Path(__file__).resolve().parents[1]
ORIGINALS = ROOT / "docs" / "mvp2b" / "r1" / "real-run-nemotron"
OLD_ERROR_CAP = 20
REPLAY_DATE = "2026-12-03"  # stamped value for the replay; the originals are not changed
PROBE_LABEL = "HAND-MODIFIED DIAGNOSTIC PROBE - not LLM output, not a validated plan, never saved"


def verify_originals() -> dict[str, str]:
    """Every preserved file must match the SHA256SUMS written at capture time."""
    digests: dict[str, str] = {}
    for line in (ORIGINALS / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split(maxsplit=1)
        actual = hashlib.sha256((ORIGINALS / name).read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"original evidence changed: {name}")
        digests[name.removeprefix("./")] = actual
    present = {str(path.relative_to(ORIGINALS)) for path in ORIGINALS.rglob("*") if path.is_file()}
    if present != {*digests, "SHA256SUMS"}:
        raise SystemExit(f"original evidence has unexpected or missing files: {sorted(present ^ {*digests, 'SHA256SUMS'})}")
    return digests


def constant_slots(data: Any) -> dict[str, int]:
    """How a candidate fared on fields whose only legal value is fixed by the contract."""
    schema = contract_schema()
    defs = schema["$defs"]
    tally = {"correct": 0, "absent": 0, "wrong": 0}

    def walk(node: dict[str, Any], value: Any) -> None:
        while "$ref" in node:
            node = defs[node["$ref"].rsplit("/", 1)[-1]]
        fixed = node.get("const", node["enum"][0] if len(node.get("enum", [])) == 1 else None)
        if fixed is not None:
            if fixed is True:  # originality_declaration: authorial claim, never system-filled
                return
            tally["absent" if value is None else "correct" if value == fixed else "wrong"] += 1
        elif "properties" in node:
            for key, child in node["properties"].items():
                walk(child, value.get(key) if isinstance(value, dict) else None)
        elif "items" in node and isinstance(value, list):
            for item in value:
                walk(node["items"], item)

    walk(schema, data)
    return tally


def structural_errors(data: dict[str, Any]) -> list[dict[str, str]]:
    try:
        validate_plan_data(ROOT, data)
    except ValidationError as error:
        return [
            {"loc": ".".join(map(str, item["loc"])) or "$", "msg": item["msg"]}
            for item in error.errors(include_input=False, include_url=False, include_context=False)
        ]
    return []


def replay() -> tuple[dict[str, Any], dict[str, str]]:
    before = verify_originals()
    original = json.loads((ORIGINALS / "run" / "manifest.json").read_text(encoding="utf-8"))
    briefing_sha = original["briefing"]["sha256"]
    candidates: list[dict[str, Any]] = []
    corrections: dict[str, str] = {}
    stamped_data: list[dict[str, Any]] = []

    for number, recorded in enumerate(original["attempts"], start=1):
        raw = (ORIGINALS / "run" / "attempts" / f"attempt-{number:02d}.raw.txt").read_bytes()
        parsed = parse_candidate(raw.decode("utf-8"))
        constants = constant_slots(parsed.data)  # measured before any stamping
        stamped = stamp_provenance(
            parsed.data,
            briefing_sha256=briefing_sha,
            prompt_version=PLANNER_PROMPT_VERSION,
            created_date=REPLAY_DATE,
            automatic_planner=("openai_compatible", "nvidia-nemotron-3.5-super-vl-free"),
        )
        stamped_data.append(parsed.data)
        try:
            validate_plan_data(ROOT, parsed.data)
        except ValidationError as error:
            feedback = diagnose(parsed.data, error)
        else:
            raise SystemExit(f"attempt {number} was rejected in the real run but validates now")
        errors = structural_errors(copy.deepcopy(parsed.data))
        scenes = parsed.data.get("scenes", [])
        full_script = (parsed.data.get("project") or {}).get("full_script") or parsed.data.get("full_script")
        corrections[f"correction-after-attempt-{number:02d}.txt"] = correction_prompt(feedback) + "\n"
        candidates.append(
            {
                "attempt": number,
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
                "matches_recorded_sha256": hashlib.sha256(raw).hexdigest() == recorded["raw_sha256"],
                "outcome": "INVALID",
                "normalizations": parsed.normalizations,
                "provenance_stamped": stamped,
                "structural_errors_total": len(errors),
                "reproduces_recorded_errors": errors[:OLD_ERROR_CAP] == recorded["errors"],
                "hidden_from_model_by_old_cap": errors[OLD_ERROR_CAP:],
                "r2_feedback": feedback,
                "scene_count": len(scenes),
                "scenes_with_duration_seconds": sum(s.get("duration_seconds") is not None for s in scenes),
                "narration_characters": sum(len(s.get("narration", "")) for s in scenes),
                "full_script_equals_joined_narrations": full_script
                == "\n\n".join(s.get("narration", "") for s in scenes),
                "contract_constants": constants,
            }
        )

    fixture = json.loads((ROOT / "fixtures" / "mvp2a-first-story.json").read_text(encoding="utf-8"))
    probe = copy.deepcopy(stamped_data[-1])
    added = ["video.background", "video.narration_direction", "video.default_transition"]
    for path in added:
        key = path.split(".")[1]
        probe["video"][key] = fixture["video"][key]
    after_blocks = structural_errors(copy.deepcopy(probe))
    for scene in probe["scenes"]:
        scene["duration_seconds"] = None
    after_durations = structural_errors(copy.deepcopy(probe))
    probes = {
        "label": PROBE_LABEL,
        "source": "attempt 3",
        "steps": [
            {"hand_edit": f"added {', '.join(added)} copied from the MVP2-A fixture", "errors": after_blocks},
            {"hand_edit": "also set duration_seconds=null in all scenes", "errors": after_durations},
        ],
    }

    capabilities = build_capabilities(ROOT)
    briefing_path = ROOT / "docs" / "mvp2b" / "demo" / "briefing.md"
    prompt = build_prompt(briefing_path.read_text(encoding="utf-8"), briefing_sha, capabilities)
    corrections["prompt-r2.json"] = (
        json.dumps({"system": prompt.system, "user": prompt.user, "response_schema": prompt.response_schema},
                   ensure_ascii=False, indent=2) + "\n"
    )
    if verify_originals() != before:
        raise SystemExit("original evidence changed during replay")
    report = {
        "kind": "offline replay; no network, no provider call, no new LLM output",
        "originals": before,
        "originals_unchanged_after_replay": True,
        "briefing_matches_recorded_sha256": hashlib.sha256(briefing_path.read_bytes()).hexdigest() == briefing_sha,
        "candidates": candidates,
        "probes": probes,
        "r2_prompt": {
            "revision": PROMPT_REVISION,
            "sha256": prompt.sha256,
            "response_schema_sha256": prompt.response_schema_sha256,
            "generation_narrowings": list(GENERATION_NARROWINGS),
            "recorded_r1_sha256": original["prompt"]["sha256"],
        },
        "verdict": "all three real R1 candidates remain INVALID under R2 validation; this replay calls no provider",
    }
    return report, corrections


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "mvp2b" / "r2" / "evidence")
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ORIGINALS or ORIGINALS in output.parents:
        raise SystemExit("refusing to write into the preserved originals")
    report, texts = replay()
    output.mkdir(parents=True, exist_ok=True)
    texts["replay.json"] = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    for name, text in texts.items():
        (output / name).write_text(text, encoding="utf-8")
    sums = "".join(
        f"{hashlib.sha256((output / name).read_bytes()).hexdigest()}  {name}\n" for name in sorted(texts)
    )
    (output / "SHA256SUMS").write_text(sums, encoding="utf-8")
    for item in report["candidates"]:
        print(
            f"attempt {item['attempt']}: INVALID; {item['structural_errors_total']} errors "
            f"({len(item['hidden_from_model_by_old_cap'])} hidden before), {len(item['r2_feedback'])} R2 groups, "
            f"reproduces={item['reproduces_recorded_errors']}, constants={item['contract_constants']}"
        )
    for step in report["probes"]["steps"]:
        print(f"probe ({step['hand_edit']}): {len(step['errors'])} error(s)")
    print(report["verdict"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
