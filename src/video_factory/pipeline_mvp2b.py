"""MVP2-B: briefing -> (optional LLM) candidate -> validated, reviewable CreativePlan 2.0.

This module stops at "validated, NOT approved". It never calls ``approve_mvp2a`` and
never renders: approval receipts stay a separate, human act (see AGENTS.md invariant 2).
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .capabilities import PLANNER_PROMPT_VERSION, build_capabilities
from .hashing import sha256_file, stable_hash
from .pipeline import atomic_json
from .planner.base import (
    MAX_BRIEFING_CHARS,
    MAX_CANDIDATE_BYTES,
    MAX_CORRECTION_ATTEMPTS,
    Correction,
    PlannerError,
    PlannerProvider,
    PlanRequest,
    ProviderError,
    ResponseFormatRejected,
)
from .planner.feedback import diagnose
from .planner.prompt import PROMPT_REVISION, build_prompt
from .planner.providers import read_checked_bytes, read_text_file
from .planner.validation import (
    CandidateFormatError,
    parse_candidate,
    stamp_provenance,
    validate_plan_data,
)

MVP2B_MANIFEST_VERSION = "mvp2b-run-v1"
MVP2B_NAMESPACE = Path("build") / "mvp2b"
_ARTIFACTS = ("briefing.md", "prompt.json", "candidate.raw.txt", "plan.validated.json")


class PlanGenerationError(PlannerError):
    """Generation or validation failed; diagnostics were preserved in ``manifest_path``."""

    def __init__(self, message: str, manifest_path: Path | None = None):
        super().__init__(message)
        self.manifest_path = manifest_path


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _artifact_entry(root: Path, path: Path) -> dict[str, Any]:
    return {
        "path": str(path.relative_to(root)),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def _verified_cache(out_dir: Path, root: Path) -> dict[str, Any] | None:
    """A manifest alone is not a cache hit: every artifact must still match on disk.

    The manifest is data on disk, so it is validated, not trusted: artifact paths are
    confined to the run directory and identity fields must agree with the artifacts.
    """
    try:
        manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("status") != "VALIDATED_NOT_APPROVED" or manifest.get("run_id") != out_dir.name:
            return None
        artifacts = manifest["artifacts"]
        if set(artifacts) != set(_ARTIFACTS):
            return None
        for name, entry in artifacts.items():
            if Path(entry["path"]).parts != (*MVP2B_NAMESPACE.parts, out_dir.name, name):
                return None
            target = root / entry["path"]
            if not target.is_file() or target.is_symlink():
                return None
            if sha256_file(target) != entry["sha256"] or target.stat().st_size != entry["bytes"]:
                return None
        if manifest["plan_sha256"] != artifacts["plan.validated.json"]["sha256"]:
            return None
        manifest["project_id"], manifest["llm_generated"], manifest["warnings"], manifest["next"]  # noqa: B018
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return manifest


def _explain(data: dict[str, Any] | None, error: ValidationError) -> list[dict[str, str]]:
    """Feedback for a rejection; a diagnostics defect must not lose the failed-run record."""
    try:
        return diagnose(data, error)
    except Exception as failure:  # noqa: BLE001 - the candidate stays rejected either way
        return [{"loc": "$", "msg": f"candidate rejected; diagnostics failed ({type(failure).__name__})"}]


def read_briefing(path: Path) -> tuple[str, str]:
    raw, text = read_checked_bytes(path.resolve(), MAX_BRIEFING_CHARS * 4, "briefing")
    if not text.strip():
        raise PlannerError("briefing is empty")
    if len(text) > MAX_BRIEFING_CHARS:
        raise PlannerError(f"briefing exceeds {MAX_BRIEFING_CHARS} characters")
    return text, hashlib.sha256(raw).hexdigest()


def plan_mvp2b(
    project_root: Path,
    briefing_path: Path,
    provider: PlannerProvider,
    *,
    force: bool = False,
    max_corrections: int = MAX_CORRECTION_ATTEMPTS,
    today: date | None = None,
) -> dict[str, Any]:
    if not 0 <= max_corrections <= MAX_CORRECTION_ATTEMPTS:
        raise PlannerError(f"max corrections must be between 0 and {MAX_CORRECTION_ATTEMPTS}")
    root = project_root.resolve()
    briefing_text, briefing_sha = read_briefing(briefing_path)
    capabilities = build_capabilities(root)
    prompt = build_prompt(briefing_text, briefing_sha, capabilities)
    description = provider.describe()
    run_id = stable_hash(
        {
            "briefing": briefing_sha,
            "capabilities": capabilities["capabilities_sha256"],
            "prompt": prompt.sha256,
            "provider": description,
        }
    )[:16]
    out_dir = root / MVP2B_NAMESPACE / run_id

    if not force:
        cached = _verified_cache(out_dir, root)
        if cached is not None:
            return _result(cached, root, cache="HIT", executed_provider_calls=0)

    # A real (re)run supersedes anything previously stored under this identity.
    shutil.rmtree(out_dir / "attempts", ignore_errors=True)
    created = (today or date.today()).isoformat()
    automatic = (
        (provider.planner_kind, provider.planner_version()) if provider.is_automatic else None
    )
    attempts: list[dict[str, Any]] = []
    correction: Correction | None = None
    validated = None
    stamped: list[dict[str, Any]] = []
    normalizations: list[str] = []
    final_text = ""
    provider_calls = 0
    failure_reason = ""
    budget = 1 + (max_corrections if provider.supports_correction else 0)

    for number in range(1, budget + 1):
        request = PlanRequest(prompt.system, prompt.user, correction, prompt.response_schema)
        try:
            provider_calls += 1
            candidate = provider.generate(request)
            encoded = candidate.text.encode("utf-8")
        except ResponseFormatRejected as error:
            # The refused call is spent; a remaining slot of the same budget may use the fallback.
            attempts.append(
                {
                    "attempt": number,
                    "outcome": "FORMAT_REJECTED",
                    "error": str(error),
                    "request": error.request_info,
                }
            )
            failure_reason = f"provider error: {error}"
            continue
        except ProviderError as error:
            attempts.append({"attempt": number, "outcome": "PROVIDER_ERROR", "error": str(error)})
            failure_reason = f"provider error: {error}"
            break
        except PlannerError as error:
            attempts.append({"attempt": number, "outcome": "INPUT_ERROR", "error": str(error)})
            failure_reason = str(error)
            break
        except Exception as error:  # noqa: BLE001 - diagnostics must survive any provider bug
            attempts.append(
                {"attempt": number, "outcome": "INTERNAL_ERROR", "error": type(error).__name__}
            )
            failure_reason = f"unexpected provider failure ({type(error).__name__})"
            break
        attempt: dict[str, Any] = {
            "attempt": number,
            "raw_sha256": hashlib.sha256(encoded).hexdigest(),
            "raw_bytes": len(encoded),
            "provider_meta": candidate.meta,
        }
        errors: list[dict[str, str]]
        parsed = None
        # preserved before any analysis, so even a crash while analysing keeps the evidence
        raw_path = out_dir / "attempts" / f"attempt-{number:02d}.raw.txt"
        _atomic_text(raw_path, candidate.text)
        try:
            parsed = parse_candidate(candidate.text)
            # Every change made to a candidate is recorded, whether or not it is accepted.
            attempt["normalizations"] = parsed.normalizations
            stamped = stamp_provenance(
                parsed.data,
                briefing_sha256=briefing_sha,
                prompt_version=PLANNER_PROMPT_VERSION,
                created_date=created,
                automatic_planner=automatic,
            )
            attempt["provenance_stamped"] = stamped
            validated = validate_plan_data(root, parsed.data)
            normalizations = parsed.normalizations
            final_text = candidate.text
            attempt["outcome"] = "VALID"
            attempts.append(attempt)
            raw_path.unlink()  # an accepted candidate is stored as candidate.raw.txt
            if not any(raw_path.parent.iterdir()):
                raw_path.parent.rmdir()
            break
        except CandidateFormatError as error:
            errors = error.errors
        except ValidationError as error:
            errors = _explain(parsed.data if parsed else None, error)
        except RecursionError:
            errors = [{"loc": "$", "msg": "candidate is nested too deeply"}]
        except RuntimeError as error:  # catalog reference / catalog file problems
            errors = [{"loc": "assets", "msg": str(error)[:240]}]
        attempt["outcome"] = "INVALID"
        attempt["errors"] = errors
        attempts.append(attempt)
        failure_reason = f"candidate rejected: {len(errors)} validation error group(s)"
        resend = candidate.text if len(encoded) <= MAX_CANDIDATE_BYTES else "(resposta anterior omitida: grande demais)"
        correction = Correction(resend, errors)

    base_manifest: dict[str, Any] = {
        "manifest_version": MVP2B_MANIFEST_VERSION,
        "run_id": run_id,
        "briefing": {"sha256": briefing_sha, "name": briefing_path.name},
        "capabilities_sha256": capabilities["capabilities_sha256"],
        "prompt": {
            "version": prompt.prompt_version,
            "revision": PROMPT_REVISION,
            "sha256": prompt.sha256,
            "response_schema_sha256": prompt.response_schema_sha256,
        },
        "provider": description,
        "llm_generated": provider.is_automatic,
        "provider_calls": provider_calls,
        "max_corrections": max_corrections if provider.supports_correction else 0,
        "attempts": attempts,
        "approval": "NOT_DONE",
        "human_review": "NOT_DONE",
    }

    if validated is None:
        for stale in _ARTIFACTS:  # a failed run must not leave a plan that looks usable
            (out_dir / stale).unlink(missing_ok=True)
        atomic_json(
            out_dir / "attempts" / "prompt.json",
            {"system": prompt.system, "user": prompt.user, "response_schema": prompt.response_schema},
        )
        manifest = {**base_manifest, "status": "FAILED", "reason": failure_reason}
        manifest_path = out_dir / "manifest.json"
        atomic_json(manifest_path, manifest)
        raise PlanGenerationError(
            f"{failure_reason}; diagnostics: {manifest_path.relative_to(root)}", manifest_path
        )

    _atomic_text(out_dir / "briefing.md", briefing_text)
    atomic_json(
        out_dir / "prompt.json",
        {"system": prompt.system, "user": prompt.user, "response_schema": prompt.response_schema},
    )
    _atomic_text(out_dir / "candidate.raw.txt", final_text)
    plan_path = out_dir / "plan.validated.json"
    atomic_json(plan_path, validated.plan.model_dump(mode="json"))

    manifest = {
        **base_manifest,
        "status": "VALIDATED_NOT_APPROVED",
        "project_id": validated.plan.project.project_id,
        "plan_sha256": sha256_file(plan_path),
        "scene_count": len(validated.plan.scenes),
        "originality_declaration": "declared by the candidate; not verified by the system",
        "duration_estimate": {
            key: validated.estimate[key]
            for key in ("basis", "word_count", "character_count", "estimated_seconds")
        },
        "provenance_stamped": stamped,
        "normalizations": normalizations,
        "warnings": validated.warnings,
        "artifacts": {name: _artifact_entry(root, out_dir / name) for name in _ARTIFACTS},
        "next": [
            f".venv/bin/video-factory prepare-mvp2a --plan {plan_path.relative_to(root)}",
            "A human reviews the plan; only that person runs approve-mvp2a, then run-mvp2a.",
        ],
    }
    atomic_json(out_dir / "manifest.json", manifest)
    return _result(manifest, root, cache="MISS", executed_provider_calls=provider_calls)


def _result(
    manifest: dict[str, Any], root: Path, *, cache: str, executed_provider_calls: int
) -> dict[str, Any]:
    out_dir = root / MVP2B_NAMESPACE / manifest["run_id"]
    return {
        "status": "PASS",
        "stage": manifest["status"],
        "cache": cache,
        "run_id": manifest["run_id"],
        "project_id": manifest["project_id"],
        "plan": str(out_dir / "plan.validated.json"),
        "plan_sha256": manifest["plan_sha256"],
        "manifest": str(out_dir / "manifest.json"),
        "llm_generated": manifest["llm_generated"],
        "provider_calls": executed_provider_calls,
        "warnings": manifest["warnings"],
        "approval": "NOT_DONE",
        "human_review": "NOT_DONE",
        "next": manifest["next"],
    }


def validate_mvp2b(project_root: Path, plan_path: Path) -> dict[str, Any]:
    """Read-only check of an existing plan. Writes nothing and generates nothing."""
    root = project_root.resolve()
    text = read_text_file(plan_path.resolve(), 2 * 1024 * 1024, "plan")
    parsed = None
    try:
        parsed = parse_candidate(text)
        validated = validate_plan_data(root, parsed.data)
    except CandidateFormatError as error:
        raise PlannerError(f"invalid plan: {error}") from error
    except ValidationError as error:
        items = diagnose(parsed.data if parsed else None, error)
        detail = "; ".join(f"{item['loc']}: {item['msg']}" for item in items[:5])
        raise PlannerError(f"invalid plan ({len(items)} error(s)): {detail}") from error
    except RuntimeError as error:
        raise PlannerError(str(error)[:300]) from error
    return {
        "status": "PASS",
        "stage": "VALID_READ_ONLY",
        "project_id": validated.plan.project.project_id,
        "plan_sha256": sha256_file(plan_path.resolve()),
        "scene_count": len(validated.plan.scenes),
        "duration_estimate": validated.estimate,
        "warnings": validated.warnings,
        "approval": "NOT_DONE",
        "note": "Read-only: nothing was written and no receipt exists or was created.",
    }
