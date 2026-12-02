from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

# Hard limits applied to every untrusted input/output of the planning boundary.
MAX_BRIEFING_CHARS = 4000
MAX_CANDIDATE_BYTES = 256 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CORRECTION_ATTEMPTS = 2  # spec 3.4: at most two controlled corrections
MAX_REPORTED_ERRORS = 20
MAX_ERROR_MESSAGE_CHARS = 240


class PlannerError(RuntimeError):
    """Planning failed; the message is safe to show (no secrets, bounded size)."""


class ProviderError(PlannerError):
    """The provider could not produce text (network, auth, truncation, bad shape)."""


@dataclass(frozen=True)
class Correction:
    """Feedback for a bounded repair attempt. Contains no validated-input echoes."""

    previous_text: str
    errors: list[dict[str, str]]


@dataclass(frozen=True)
class PlanRequest:
    system_prompt: str
    user_prompt: str
    correction: Correction | None = None


@dataclass(frozen=True)
class RawCandidate:
    """Untrusted text exactly as the provider returned it."""

    text: str
    meta: dict[str, Any] = field(default_factory=dict)


class PlannerProvider(Protocol):
    """Smallest possible provider contract: text in, text out."""

    #: value of ``PlannerKind`` written to provenance for automatic providers
    planner_kind: str
    #: True when the provider itself produces the candidate (e.g. over a network)
    is_automatic: bool
    #: True when the provider can use ``PlanRequest.correction``
    supports_correction: bool

    def describe(self) -> dict[str, Any]:
        """Non-secret, deterministic configuration; hashed into the run identity."""
        ...

    def planner_version(self) -> str:
        """Value matching ``^[A-Za-z0-9._-]{1,40}$`` for provenance."""
        ...

    def generate(self, request: PlanRequest) -> RawCandidate: ...
