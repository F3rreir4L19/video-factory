from __future__ import annotations

import shutil
from pathlib import Path

from video_factory.subprocesses import run_command


class RemotionRenderer:
    name = "remotion"
    version = "4.0.548"

    def __init__(self, project_root: Path):
        self.project_root = project_root

    def render(self, props: Path, output: Path) -> dict:
        executable = self.project_root / "node_modules" / ".bin" / "remotion"
        if not executable.is_file():
            raise RuntimeError("Remotion is not installed; run npm ci")
        browser = shutil.which("chromium") or shutil.which("chromium-browser")
        if browser is None:
            raise RuntimeError("Chromium is required for the pinned offline headless render")
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_name(f".{output.stem}.tmp{output.suffix}")
        temporary.unlink(missing_ok=True)
        result = run_command(
            [
                str(executable),
                "render",
                "renderer/src/index.tsx",
                "VideoFactoryMVP",
                str(temporary),
                f"--props={props}",
                "--codec=h264",
                "--pixel-format=yuv420p",
                "--crf=18",
                "--log=error",
                "--public-dir=renderer/public",
                f"--browser-executable={browser}",
                "--concurrency=2",
            ],
            cwd=self.project_root,
        )
        temporary.replace(output)
        return {
            "provider": self.name,
            "version": self.version,
            "browser": browser,
            "headless": True,
            "stderr_tail": result.stderr[-1000:],
        }

