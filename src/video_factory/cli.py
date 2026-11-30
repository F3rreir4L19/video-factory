from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .models import SceneSpec
from .pipeline import STEPS, SimulatedInterruption, read_state, run_mvp1


def default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="video-factory")
    subcommands = root.add_subparsers(dest="command", required=True)

    run = subcommands.add_parser("run-mvp1", help="Generate the recoverable local MVP video")
    run.add_argument("--project-root", type=Path, default=default_root())
    run.add_argument("--fixture", type=Path)
    run.add_argument("--fail-after", choices=STEPS)

    schema = subcommands.add_parser("export-schema", help="Export versioned SceneSpec JSON Schema")
    schema.add_argument("--output", type=Path, default=default_root() / "schemas" / "scene-spec-v1.schema.json")

    state = subcommands.add_parser("show-state", help="Print run/step/artifact state")
    state.add_argument("--project-root", type=Path, default=default_root())
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "run-mvp1":
            result = run_mvp1(args.project_root, args.fixture, args.fail_after)
        elif args.command == "export-schema":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.output.with_suffix(args.output.suffix + ".tmp")
            temporary.write_text(
                json.dumps(SceneSpec.model_json_schema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            temporary.replace(args.output)
            result = {"status": "PASS", "schema": str(args.output)}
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
