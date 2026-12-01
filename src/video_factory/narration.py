from __future__ import annotations

from dataclasses import dataclass

from .models import NarrationDirection, NarrationProfile


PROFILE_SPEEDS: dict[NarrationProfile, float] = {
    NarrationProfile.CONVERSATIONAL: 1.0,
    NarrationProfile.DOCUMENTARY: 0.94,
    NarrationProfile.EDUCATIONAL: 0.92,
    NarrationProfile.SUSPENSE: 0.88,
    NarrationProfile.ENERGETIC: 1.08,
}

PROFILE_NARRATIVE_PAUSES: dict[NarrationProfile, tuple[float, float]] = {
    NarrationProfile.CONVERSATIONAL: (0.0, 0.05),
    NarrationProfile.DOCUMENTARY: (0.04, 0.12),
    NarrationProfile.EDUCATIONAL: (0.05, 0.16),
    NarrationProfile.SUSPENSE: (0.18, 0.45),
    NarrationProfile.ENERGETIC: (0.0, 0.0),
}


@dataclass(frozen=True)
class TTSCapabilities:
    speed: bool
    profile: bool
    emphasis: bool
    intensity: bool
    intent: bool
    internal_pauses: bool

    def as_dict(self) -> dict[str, bool]:
        return {
            "speed": self.speed,
            "profile": self.profile,
            "emphasis": self.emphasis,
            "intensity": self.intensity,
            "intent": self.intent,
            "internal_pauses": self.internal_pauses,
        }


KOKORO_CAPABILITIES = TTSCapabilities(
    speed=True,
    profile=False,
    emphasis=False,
    intensity=False,
    intent=False,
    internal_pauses=False,
)

ESPEAK_CAPABILITIES = TTSCapabilities(
    speed=True,
    profile=False,
    emphasis=False,
    intensity=False,
    intent=False,
    internal_pauses=False,
)


def resolve_kokoro_direction(
    direction: NarrationDirection,
    base_speed: float,
) -> dict:
    requested_speed = direction.desired_speed
    effective_speed = requested_speed or round(
        base_speed * PROFILE_SPEEDS[direction.profile], 6
    )
    if not 0.5 <= effective_speed <= 2.0:
        raise ValueError(f"Resolved Kokoro speed is outside supported bounds: {effective_speed}")
    unsupported = ["profile", "intensity", "intent"]
    if direction.emphases:
        unsupported.append("emphasis")
    return {
        "requested": direction.model_dump(mode="json"),
        "capabilities": KOKORO_CAPABILITIES.as_dict(),
        "applied": {"speed": effective_speed},
        "unsupported": unsupported,
        "effective_speed": effective_speed,
        "structural_pauses": {
            "before_seconds": direction.pause_before_seconds,
            "after_seconds": direction.pause_after_seconds,
            "applied_by": "timeline_compositor",
        },
    }

