from __future__ import annotations

import re
from dataclasses import dataclass

from .models import AlphaIdea


def normalize_expression(expression: str) -> str:
    return re.sub(r"\s+", "", expression.lower())


# Intraday range-location geometry — Leg 1 of the four-leg recipe in memory.md.
# Matched against the whitespace-stripped expression so "close - low" still hits.
RANGE_LOCATION_PATTERNS = (
    "close-low",
    "low-close",
    "high-close",
    "close-high",
    "open-close",
    "close-open",
    "vwap-close",
    "close-vwap",
    "open-low",
    "open-vwap",
    "high-low",
)

FUNDAMENTAL_FIELDS = ("cashflow", "earnings", "sales", "assets", "equity", "pb", "pe")


def infer_family(expression: str) -> str:
    raw = expression.lower()
    compact = normalize_expression(expression)

    if "ts_regression" in compact or "group_mean(returns" in compact:
        return "idiosyncratic_residual"
    if any(pattern in compact for pattern in RANGE_LOCATION_PATTERNS):
        return "range_location"
    if "vwap" in compact:
        return "vwap_deviation"
    # Word boundaries are required here: a bare substring test makes "pe" match
    # "open", which misfiles every range-location alpha as a fundamental one.
    if any(re.search(rf"\b{field}\b", raw) for field in FUNDAMENTAL_FIELDS):
        return "fundamental_quality"
    if "ts_std_dev" in compact and "returns" in compact:
        return "idiosyncratic_volatility"
    if "returns" in compact:
        return "returns_reversal"
    return "other"


def operator_tokens(expression: str) -> set[str]:
    return set(re.findall(r"([a-zA-Z_][a-zA-Z0-9_]*)\(", expression))


@dataclass(slots=True)
class FamilyCheck:
    allowed: bool
    family: str
    score: float
    reason: str


class AlphaGuard:
    def __init__(self, submitted_markdown: str, verified_operators: set[str]) -> None:
        self.verified_operators = verified_operators
        self.submitted_expressions = self._extract_submitted_expressions(submitted_markdown)

    @staticmethod
    def _extract_submitted_expressions(markdown: str) -> list[str]:
        expressions: list[str] = []
        for line in markdown.splitlines():
            matches = re.findall(r"`([^`]+)`", line)
            expressions.extend(matches)
        return expressions

    def validate_operators(self, expression: str) -> list[str]:
        invalid: list[str] = []
        for token in operator_tokens(expression):
            if token.startswith("ts_") or token in {"rank", "winsorize", "signed_power", "group_neutralize", "group_rank"}:
                if token not in self.verified_operators:
                    invalid.append(token)
        return sorted(set(invalid))

    def novelty_check(self, expression: str, family_limit: int = 2) -> FamilyCheck:
        family = infer_family(expression)
        normalized = normalize_expression(expression)
        same_family = 0
        highest_overlap = 0.0
        for existing in self.submitted_expressions:
            existing_family = infer_family(existing)
            if existing_family == family:
                same_family += 1
            score = self._overlap_score(normalized, normalize_expression(existing))
            highest_overlap = max(highest_overlap, score)
        if highest_overlap >= 0.92:
            return FamilyCheck(False, family, highest_overlap, "Expression is too close to a submitted alpha.")
        if same_family > family_limit:
            return FamilyCheck(False, family, highest_overlap, f"Family '{family}' is already crowded in submitted alphas.")
        return FamilyCheck(True, family, highest_overlap, "Candidate clears the local novelty guard.")

    @staticmethod
    def _overlap_score(left: str, right: str) -> float:
        left_tokens = set(re.split(r"[^a-z0-9_]+", left)) - {""}
        right_tokens = set(re.split(r"[^a-z0-9_]+", right)) - {""}
        if not left_tokens or not right_tokens:
            return 0.0
        shared = len(left_tokens & right_tokens)
        total = len(left_tokens | right_tokens)
        return shared / total

    def prepare_idea(self, idea: AlphaIdea, family_limit: int = 2) -> AlphaIdea:
        invalid = self.validate_operators(idea.expression)
        if invalid:
            raise ValueError(f"Expression contains unverified operators: {', '.join(invalid)}")
        check = self.novelty_check(idea.expression, family_limit=family_limit)
        if not check.allowed:
            raise ValueError(check.reason)
        idea.family = check.family
        if not idea.novelty_rationale:
            idea.novelty_rationale = check.reason
        return idea
