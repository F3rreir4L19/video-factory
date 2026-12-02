from __future__ import annotations

from pathlib import Path
from typing import Protocol

from video_factory.models import CreativePlan, P1ASceneSpec, P1BSceneSpec, SceneSpec
from video_factory.narration import TTSCapabilities


AnySceneSpec = SceneSpec | P1ASceneSpec | P1BSceneSpec | CreativePlan


class TTSProvider(Protocol):
    name: str
    capabilities: TTSCapabilities

    def synthesize(self, spec: AnySceneSpec, output: Path) -> dict: ...


class AlignmentProvider(Protocol):
    name: str

    def align(self, spec: SceneSpec, output: Path) -> dict: ...


class RendererProvider(Protocol):
    name: str

    def render(self, props: Path, output: Path) -> dict: ...

