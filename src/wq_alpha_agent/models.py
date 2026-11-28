from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


# Mirrors the payload BRAIN's own web client sends. Every key is required —
# omitting instrumentType/unitHandling/visualization makes the POST 400.
# Values follow the OS-biased defaults in CLAUDE.md Section 4.2.
DEFAULT_SETTINGS = {
    "instrumentType": "EQUITY",
    "region": "USA",
    "universe": "TOP2000",
    "delay": 1,
    "neutralization": "SUBINDUSTRY",
    "decay": 12,
    "truncation": 0.05,
    "pasteurization": "ON",
    "unitHandling": "VERIFY",
    "nanHandling": "ON",
    "language": "FASTEXPR",
    "testPeriod": "P1Y",
    "visualization": False,
}


# BRAIN rejects lowercase enum values. The model happily returns "on" /
# "Subindustry" and invents keys like "nan_handling" — both make the POST 400,
# so every model-supplied settings block goes through here first.
ENUM_SETTING_KEYS = (
    "instrumentType",
    "region",
    "universe",
    "neutralization",
    "pasteurization",
    "unitHandling",
    "nanHandling",
    "language",
)


def normalize_settings(settings: dict[str, Any] | None) -> dict[str, Any]:
    merged = DEFAULT_SETTINGS.copy()
    for key, value in (settings or {}).items():
        if key not in DEFAULT_SETTINGS:
            continue  # drop invented keys rather than letting BRAIN reject them

        # BRAIN's pasteurization and nanHandling fields are ON/OFF choice
        # fields, not booleans. LLMs sometimes return JSON true/false; sending
        # those through as Python bools becomes the invalid API choice "True".
        if key in {"pasteurization", "nanHandling"}:
            if isinstance(value, bool):
                value = "ON" if value else "OFF"
            elif isinstance(value, str):
                normalized = value.strip().upper()
                if normalized in {"TRUE", "ON", "YES", "1"}:
                    value = "ON"
                elif normalized in {"FALSE", "OFF", "NO", "0"}:
                    value = "OFF"
                else:
                    value = normalized
        elif key in ENUM_SETTING_KEYS and isinstance(value, str):
            value = value.strip().upper()

        merged[key] = value
    return merged


@dataclass(slots=True)
class AlphaIdea:
    expression: str
    family: str
    rationale: str
    settings: dict[str, Any] = field(default_factory=lambda: DEFAULT_SETTINGS.copy())
    novelty_rationale: str = ""
    refinement_rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class GateResult:
    name: str
    passed: bool
    value: Any
    requirement: str
    notes: str = ""


@dataclass(slots=True)
class Evaluation:
    alpha_id: str
    all_passed: bool
    gates: list[GateResult]
    raw_result: dict[str, Any]
    summary: str
    next_action: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_id": self.alpha_id,
            "all_passed": self.all_passed,
            "gates": [asdict(gate) for gate in self.gates],
            "raw_result": self.raw_result,
            "summary": self.summary,
            "next_action": self.next_action,
        }


@dataclass(slots=True)
class IterationRecord:
    iteration: int
    idea: AlphaIdea
    evaluation: Evaluation

    def to_dict(self) -> dict[str, Any]:
        return {
            "iteration": self.iteration,
            "idea": self.idea.to_dict(),
            "evaluation": self.evaluation.to_dict(),
        }
