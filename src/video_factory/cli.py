from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .capabilities import CAPABILITIES_SNAPSHOT, capabilities_json
from .experiments_p1c import P1C_STEPS, run_p1c_experiments
from .models import CreativePlan, P1ASceneSpec, P1BSceneSpec, P1CExperimentSpec, SceneSpec
from .narration_samples import generate_narration_samples
from .pipeline import STEPS, SimulatedInterruption, read_state, run_mvp1
from .pipeline_p1a import P1A_STEPS, run_p1a
from .pipeline_p1b import P1B_STEPS, run_p1b, run_p1b_demos
from .pipeline_mvp2a import (
    MVP2A_STEPS,
    approve_mvp2a,
    prepare_mvp2a,
    run_mvp2a,
)
from .pipeline_mvp2b import plan_mvp2b, validate_mvp2b
from .planner.providers import (
    RESPONSE_FORMATS,
    ManualImportProvider,
    OpenAICompatibleProvider,
)
from .tts_comparison import generate_tts_comparison


def default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def add_openai_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--base-url", default=os.environ.get("VF_PLANNER_BASE_URL"))
    parser.add_argument("--model", default=os.environ.get("VF_PLANNER_MODEL"))
    parser.add_argument("--api-key-env", default="VF_PLANNER_API_KEY", help="NAME of the env var holding the key")
    parser.add_argument("--allow-remote", action="store_true", help="permit non-loopback https endpoints (may incur cost)")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--max-output-tokens", type=int, default=8192)
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--no-json-mode", action="store_true")
    parser.add_argument(
        "--response-format",
        choices=RESPONSE_FORMATS,
        default="auto",
        help="auto: json_schema only when the provider catalog proves support, else json_object",
    )


def build_openai_provider(args: argparse.Namespace) -> OpenAICompatibleProvider:
    if not args.base_url or not args.model:
        raise RuntimeError(
            "openai-compatible needs --base-url and --model "
            "(or VF_PLANNER_BASE_URL / VF_PLANNER_MODEL)"
        )
    return OpenAICompatibleProvider(
        base_url=args.base_url,
        model=args.model,
        api_key_env=args.api_key_env,
        allow_remote=args.allow_remote,
        timeout_seconds=args.timeout,
        max_output_tokens=args.max_output_tokens,
        temperature=args.temperature,
        json_mode=not args.no_json_mode,
        response_format=args.response_format,
    )


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="video-factory")
    subcommands = root.add_subparsers(dest="command", required=True)

    run = subcommands.add_parser("run-mvp1", help="Generate the recoverable local MVP video")
    run.add_argument("--project-root", type=Path, default=default_root())
    run.add_argument("--fixture", type=Path)
    run.add_argument("--fail-after", choices=STEPS)

    p1a = subcommands.add_parser(
        "run-p1a",
        help="Generate the P1-A reference with local Kokoro and word-highlight captions",
    )
    p1a.add_argument("--project-root", type=Path, default=default_root())
    p1a.add_argument("--fixture", type=Path)
    p1a.add_argument("--fail-after", choices=P1A_STEPS)

    p1b = subcommands.add_parser(
        "run-p1b",
        help="Generate a P1-B video with narrative direction and adaptive timing",
    )
    p1b.add_argument("--project-root", type=Path, default=default_root())
    p1b.add_argument("--fixture", type=Path)
    p1b.add_argument("--fail-after", choices=P1B_STEPS)

    p1b_demos = subcommands.add_parser(
        "run-p1b-demos",
        help="Generate the informative and narrated-story P1-B demonstrations",
    )
    p1b_demos.add_argument("--project-root", type=Path, default=default_root())

    p1c = subcommands.add_parser(
        "run-p1c-experiments",
        help="Generate controlled voice, profile, and audiovisual timing comparisons",
    )
    p1c.add_argument("--project-root", type=Path, default=default_root())
    p1c.add_argument("--fixture", type=Path)
    p1c.add_argument("--fail-after", choices=P1C_STEPS)

    prepare = subcommands.add_parser(
        "prepare-mvp2a",
        help="Validate a CreativePlan and prepare it for explicit human approval",
    )
    prepare.add_argument("--project-root", type=Path, default=default_root())
    prepare.add_argument("--plan", type=Path, required=True)

    approve = subcommands.add_parser(
        "approve-mvp2a",
        help="Create a hash-bound approval receipt for a reviewed CreativePlan",
    )
    approve.add_argument("--project-root", type=Path, default=default_root())
    approve.add_argument("--plan", type=Path, required=True)
    approve.add_argument("--approved-by", required=True)
    approve.add_argument("--output", type=Path)

    mvp2a = subcommands.add_parser(
        "run-mvp2a",
        help="Render an approved MVP2-A CreativePlan with the local pipeline",
    )
    mvp2a.add_argument("--project-root", type=Path, default=default_root())
    mvp2a.add_argument("--plan", type=Path, required=True)
    mvp2a.add_argument("--approval", type=Path, required=True)
    mvp2a.add_argument("--fail-after", choices=MVP2A_STEPS)

    capabilities = subcommands.add_parser(
        "export-capabilities",
        help="Export the machine-readable CreativePlan 2.0 capability catalog",
    )
    capabilities.add_argument("--project-root", type=Path, default=default_root())
    capabilities.add_argument("--output", type=Path)

    plan = subcommands.add_parser(
        "plan-mvp2b",
        help="Briefing -> candidate (manual import or optional LLM) -> validated plan; never approves",
    )
    plan.add_argument("--project-root", type=Path, default=default_root())
    plan.add_argument("--briefing", type=Path, required=True)
    plan.add_argument("--provider", choices=("manual-import", "openai-compatible"), required=True)
    plan.add_argument("--candidate", type=Path, help="manual-import: externally produced CreativePlan JSON")
    add_openai_options(plan)
    plan.add_argument("--max-corrections", type=int, default=2)
    plan.add_argument("--force", action="store_true", help="ignore a valid cached run and call the provider again")

    probe = subcommands.add_parser(
        "check-planner",
        help="Validate planner configuration (key presence, free-only catalog proof) without generating",
    )
    add_openai_options(probe)

    check = subcommands.add_parser(
        "validate-mvp2b",
        help="Read-only validation of an existing CreativePlan (writes and generates nothing)",
    )
    check.add_argument("--project-root", type=Path, default=default_root())
    check.add_argument("--plan", type=Path, required=True)

    schema = subcommands.add_parser("export-schema", help="Export versioned SceneSpec JSON Schema")
    schema.add_argument("--output", type=Path, default=default_root() / "schemas" / "scene-spec-v1.schema.json")

    p1a_schema = subcommands.add_parser(
        "export-p1a-schema",
        help="Export the versioned P1-A SceneSpec JSON Schema",
    )
    p1a_schema.add_argument(
        "--output",
        type=Path,
        default=default_root() / "schemas" / "scene-spec-v1.1.schema.json",
    )

    p1b_schema = subcommands.add_parser(
        "export-p1b-schema",
        help="Export the versioned P1-B SceneSpec JSON Schema",
    )
    p1b_schema.add_argument(
        "--output",
        type=Path,
        default=default_root() / "schemas" / "scene-spec-v1.2.schema.json",
    )

    p1c_schema = subcommands.add_parser(
        "export-p1c-schema",
        help="Export the versioned P1-C experiment JSON Schema",
    )
    p1c_schema.add_argument(
        "--output",
        type=Path,
        default=default_root() / "schemas" / "p1c-experiment-v1.schema.json",
    )

    mvp2a_schema = subcommands.add_parser(
        "export-mvp2a-schema",
        help="Export the versioned MVP2-A CreativePlan JSON Schema",
    )
    mvp2a_schema.add_argument(
        "--output",
        type=Path,
        default=default_root() / "schemas" / "creative-plan-v2.schema.json",
    )

    comparison = subcommands.add_parser(
        "compare-tts",
        help="Generate matched Kokoro/eSpeak pt-BR samples for human review",
    )
    comparison.add_argument("--project-root", type=Path, default=default_root())
    comparison.add_argument("--text-file", type=Path)

    p1b_samples = subcommands.add_parser(
        "generate-p1b-narration-samples",
        help="Generate matched Kokoro samples for the five P1-B narrative profiles",
    )
    p1b_samples.add_argument("--project-root", type=Path, default=default_root())
    p1b_samples.add_argument("--text-file", type=Path)

    state = subcommands.add_parser("show-state", help="Print run/step/artifact state")
    state.add_argument("--project-root", type=Path, default=default_root())
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "run-mvp1":
            result = run_mvp1(args.project_root, args.fixture, args.fail_after)
        elif args.command == "run-p1a":
            result = run_p1a(args.project_root, args.fixture, args.fail_after)
        elif args.command == "run-p1b":
            result = run_p1b(args.project_root, args.fixture, args.fail_after)
        elif args.command == "run-p1b-demos":
            result = run_p1b_demos(args.project_root)
        elif args.command == "run-p1c-experiments":
            result = run_p1c_experiments(
                args.project_root, args.fixture, args.fail_after
            )
        elif args.command == "prepare-mvp2a":
            result = prepare_mvp2a(args.project_root, args.plan)
        elif args.command == "approve-mvp2a":
            result = approve_mvp2a(
                args.project_root, args.plan, args.approved_by, args.output
            )
        elif args.command == "run-mvp2a":
            result = run_mvp2a(
                args.project_root, args.plan, args.approval, args.fail_after
            )
        elif args.command == "export-capabilities":
            destination = args.output or args.project_root / CAPABILITIES_SNAPSHOT
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_suffix(destination.suffix + ".tmp")
            temporary.write_text(capabilities_json(args.project_root), encoding="utf-8")
            temporary.replace(destination)
            result = {"status": "PASS", "capabilities": str(destination)}
        elif args.command == "plan-mvp2b":
            if args.provider == "manual-import":
                if args.candidate is None:
                    raise RuntimeError("--candidate is required for manual-import")
                provider = ManualImportProvider(args.candidate)
            else:
                provider = build_openai_provider(args)
            result = plan_mvp2b(
                args.project_root,
                args.briefing,
                provider,
                force=args.force,
                max_corrections=args.max_corrections,
            )
        elif args.command == "check-planner":
            probe_provider = build_openai_provider(args)
            report = probe_provider.preflight()
            ready = report["api_key_present"] or not probe_provider.requires_api_key
            result = {"status": "PASS" if ready else "NOT_READY", **report}
            if not ready:
                result["reason"] = f"environment variable {args.api_key_env} is not set"
                print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True), file=sys.stderr)
                return 1
        elif args.command == "validate-mvp2b":
            result = validate_mvp2b(args.project_root, args.plan)
        elif args.command == "export-schema":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.output.with_suffix(args.output.suffix + ".tmp")
            temporary.write_text(
                json.dumps(SceneSpec.model_json_schema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            temporary.replace(args.output)
            result = {"status": "PASS", "schema": str(args.output)}
        elif args.command == "export-p1a-schema":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.output.with_suffix(args.output.suffix + ".tmp")
            temporary.write_text(
                json.dumps(
                    P1ASceneSpec.model_json_schema(),
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            temporary.replace(args.output)
            result = {"status": "PASS", "schema": str(args.output)}
        elif args.command == "export-p1b-schema":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.output.with_suffix(args.output.suffix + ".tmp")
            temporary.write_text(
                json.dumps(
                    P1BSceneSpec.model_json_schema(),
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            temporary.replace(args.output)
            result = {"status": "PASS", "schema": str(args.output)}
        elif args.command == "export-p1c-schema":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.output.with_suffix(args.output.suffix + ".tmp")
            temporary.write_text(
                json.dumps(
                    P1CExperimentSpec.model_json_schema(),
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            temporary.replace(args.output)
            result = {"status": "PASS", "schema": str(args.output)}
        elif args.command == "export-mvp2a-schema":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.output.with_suffix(args.output.suffix + ".tmp")
            temporary.write_text(
                json.dumps(
                    CreativePlan.model_json_schema(),
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            temporary.replace(args.output)
            result = {"status": "PASS", "schema": str(args.output)}
        elif args.command == "compare-tts":
            result = generate_tts_comparison(args.project_root, args.text_file)
        elif args.command == "generate-p1b-narration-samples":
            result = generate_narration_samples(args.project_root, args.text_file)
        else:
            result = read_state(args.project_root)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except SimulatedInterruption as error:
        print(json.dumps({"status": "INTERRUPTED", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 75
    except Exception as error:
        print(json.dumps({"status": "FAIL", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
