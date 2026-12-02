from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from .hashing import sha256_file
from .models import AssetCatalog, CreativePlan, ProductionApproval
from .pipeline import atomic_json
from .pipeline_p1b import P1BPipeline


MVP2A_PIPELINE_VERSION = "mvp2a-v1"
MVP2A_STEPS = (
    "validate",
    "tts",
    "timing",
    "audio",
    "align",
    "props",
    "render",
    "mux",
    "qa",
)


def load_creative_plan(path: Path) -> CreativePlan:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Cannot read creative plan JSON: {error}") from error
    try:
        return CreativePlan.model_validate(raw)
    except ValidationError as error:
        raise RuntimeError(f"Invalid CreativePlan: {error}") from error


def load_asset_catalog(project_root: Path, plan: CreativePlan) -> tuple[Path, AssetCatalog]:
    path = project_root / "library" / "assets" / "catalog.json"
    try:
        catalog = AssetCatalog.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise RuntimeError(f"Invalid or missing asset catalog: {error}") from error
    available = {(item.asset_id, item.version) for item in catalog.assets}
    for scene in plan.scenes:
        for reference in scene.assets:
            if (reference.asset_id, reference.version) not in available:
                raise RuntimeError(
                    f"Scene {scene.scene_id} references unavailable asset "
                    f"{reference.asset_id}@{reference.version}"
                )
    return path, catalog


def prepare_mvp2a(project_root: Path, plan_path: Path) -> dict:
    root = project_root.resolve()
    plan_path = plan_path.resolve()
    plan = load_creative_plan(plan_path)
    catalog_path, catalog = load_asset_catalog(root, plan)
    output = root / "build" / "mvp2a" / "prepared" / plan.project.project_id / "plan.validated.json"
    atomic_json(output, plan.model_dump(mode="json"))
    return {
        "status": "PASS",
        "stage": "VALIDATED_NOT_APPROVED",
        "project_id": plan.project.project_id,
        "plan": str(plan_path),
        "validated_plan": str(output),
        "plan_sha256": sha256_file(plan_path),
        "scene_count": len(plan.scenes),
        "desired_duration_seconds": plan.project.desired_duration_seconds,
        "asset_catalog": str(catalog_path),
        "asset_catalog_version": catalog.catalog_version,
        "asset_catalog_sha256": sha256_file(catalog_path),
        "next": "Review the plan, then run approve-mvp2a with --approved-by.",
    }


def approve_mvp2a(
    project_root: Path,
    plan_path: Path,
    approved_by: str,
    output: Path | None = None,
) -> dict:
    root = project_root.resolve()
    plan_path = plan_path.resolve()
    plan = load_creative_plan(plan_path)
    destination = output or root / "approvals" / f"{plan_path.stem}.approval.json"
    approval = ProductionApproval(
        schema_version="1.0",
        project_id=plan.project.project_id,
        plan_sha256=sha256_file(plan_path),
        decision="APPROVED",
        approval_scope="technical_candidate_render",
        approved_by=approved_by,
        approved_date=date.today().isoformat(),
        human_quality_review="NOT_DONE",
    )
    atomic_json(destination, approval.model_dump(mode="json"))
    return {
        "status": "PASS",
        "stage": "APPROVED_FOR_TECHNICAL_CANDIDATE",
        "approval": str(destination.resolve()),
        "plan_sha256": approval.plan_sha256,
        "human_quality_review": "NOT_DONE",
    }


class MVP2APipeline(P1BPipeline):
    spec_model = CreativePlan
    pipeline_version = MVP2A_PIPELINE_VERSION
    run_prefix = "mvp2a"
    build_namespace = "mvp2a"
    output_prefix = "video-factory-mvp2a"
    validation_label = "CreativePlan"
    visual_offset_seconds = -4 / 30
    duration_bounds = (120.0, 180.0)

    def __init__(
        self,
        project_root: Path,
        fixture: Path,
        approval: Path,
        fail_after: str | None = None,
    ):
        root = project_root.resolve()
        fixture = fixture.resolve()
        approval_path = approval.resolve()
        plan = load_creative_plan(fixture)
        catalog_path, catalog = load_asset_catalog(root, plan)
        try:
            receipt = ProductionApproval.model_validate_json(
                approval_path.read_text(encoding="utf-8")
            )
        except (OSError, ValidationError) as error:
            raise RuntimeError(f"Invalid or missing production approval: {error}") from error
        actual_hash = sha256_file(fixture)
        if receipt.project_id != plan.project.project_id:
            raise RuntimeError("Approval project_id does not match the creative plan")
        if receipt.plan_sha256 != actual_hash:
            raise RuntimeError("Approval hash does not match the creative plan; re-approval required")
        self.approval_path = approval_path
        self.approval_receipt = receipt
        super().__init__(root, fixture, fail_after=fail_after)
        self.validation_context = {
            "approval_sha256": sha256_file(approval_path),
            "asset_catalog_version": catalog.catalog_version,
            "asset_catalog_sha256": sha256_file(catalog_path),
        }

    def run(self) -> dict:
        result = super().run()
        result.update(
            {
                "approval": str(self.approval_path),
                "approval_scope": self.approval_receipt.approval_scope,
                "human_quality_review": self.approval_receipt.human_quality_review,
                "timing_strategy": "audio_first",
                "visual_offset_frames": -4,
            }
        )
        return result


def run_mvp2a(
    project_root: Path,
    plan: Path,
    approval: Path,
    fail_after: str | None = None,
) -> dict:
    root = project_root.resolve()
    return MVP2APipeline(root, plan.resolve(), approval.resolve(), fail_after=fail_after).run()
