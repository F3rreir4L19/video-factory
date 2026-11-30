from __future__ import annotations

from pathlib import Path
from typing import Protocol

from video_factory.models import SceneSpec


class TTSProvider(Protocol):
    name: str

    def synthesize(self, spec: SceneSpec, output: Path) -> dict: ...


class AlignmentProvider(Protocol):
    name: str

    def align(self, spec: SceneSpec, output: Path) -> dict: ...


class RendererProvider(Protocol):
    name: str

    def render(self, props: Path, output: Path) -> dict: ...

