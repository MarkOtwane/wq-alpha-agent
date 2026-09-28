"""Translate BRAIN alpha payloads into the flat shape GateEvaluator expects.

BRAIN returns IS stats under `alpha["is"]` with a `checks` array whose entries look
like {"name": "LOW_SHARPE", "result": "PASS", "limit": 1.25, "value": 1.39}.
The evaluator wants {"metrics": {...}, "checks": {...}}, so everything funnels
through here rather than teaching the evaluator about BRAIN's wire format.
"""

from __future__ import annotations

from typing import Any


CHECK_SHARPE = "LOW_SHARPE"
CHECK_FITNESS = "LOW_FITNESS"
CHECK_LOW_TURNOVER = "LOW_TURNOVER"
CHECK_HIGH_TURNOVER = "HIGH_TURNOVER"
CHECK_WEIGHT = "CONCENTRATED_WEIGHT"
CHECK_SUB_UNIVERSE = "LOW_SUB_UNIVERSE_SHARPE"
CHECK_COMPETITION = "MATCHES_COMPETITION"
CHECK_SELF_CORRELATION = "SELF_CORRELATION"

PENDING = "PENDING"


def index_checks(alpha: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the IS checks array keyed by check name."""
    is_block = alpha.get("is") or {}
    checks = is_block.get("checks") or []
    return {str(entry.get("name", "")).upper(): entry for entry in checks if isinstance(entry, dict)}


def _check_passed(checks: dict[str, dict[str, Any]], name: str) -> bool | None:
    entry = checks.get(name)
    if entry is None:
        return None
    result = str(entry.get("result", "")).upper()
    if result == PENDING:
        return None
    return result == "PASS"


def _check_value(checks: dict[str, dict[str, Any]], name: str) -> Any:
    entry = checks.get(name)
    if entry is None:
        return None
    if str(entry.get("result", "")).upper() == PENDING:
        return None
    return entry.get("value")


def normalize_alpha(alpha: dict[str, Any], self_correlation: float | None = None) -> dict[str, Any]:
    """Flatten a BRAIN alpha payload for GateEvaluator.

    `self_correlation` overrides the value carried on the alpha's own check, which is
    frequently PENDING right after a simulation completes.
    """
    is_block = alpha.get("is") or {}
    checks = index_checks(alpha)

    correlation = self_correlation
    if correlation is None:
        correlation = _check_value(checks, CHECK_SELF_CORRELATION)

    regular = alpha.get("regular")
    expression = regular.get("code") if isinstance(regular, dict) else regular

    return {
        "alpha_id": alpha.get("id") or alpha.get("alpha") or "unknown",
        "grade": alpha.get("grade"),
        "metrics": {
            "turnover": is_block.get("turnover"),
            "sharpe": is_block.get("sharpe"),
            "fitness": is_block.get("fitness"),
            "returns": is_block.get("returns"),
            "drawdown": is_block.get("drawdown"),
            "sub_universe_sharpe": _check_value(checks, CHECK_SUB_UNIVERSE),
        },
        "checks": {
            "weight_distribution": _check_passed(checks, CHECK_WEIGHT),
            "competition_eligibility": _check_passed(checks, CHECK_COMPETITION),
            "self_correlation": correlation,
        },
        "raw_checks": dict(checks),
        "expression": expression,
    }


def extract_self_correlation(payload: dict[str, Any]) -> float | None:
    """Pull the maximum self-correlation out of BRAIN's correlation response.

    BRAIN returns a records/schema table; the highest absolute correlation against any
    already-submitted alpha is the number gate 8 cares about.
    """
    if not isinstance(payload, dict):
        return None

    if isinstance(payload.get("max"), (int, float)):
        return float(payload["max"])

    records = payload.get("records")
    if not isinstance(records, list) or not records:
        return None

    schema = payload.get("schema") or {}
    properties = schema.get("properties") or []
    correlation_index: int | None = None
    for position, prop in enumerate(properties):
        if isinstance(prop, dict) and str(prop.get("name", "")).lower() == "correlation":
            correlation_index = position
            break

    values: list[float] = []
    for record in records:
        if isinstance(record, dict):
            candidate = record.get("correlation")
        elif isinstance(record, list):
            if correlation_index is not None and correlation_index < len(record):
                candidate = record[correlation_index]
            else:
                candidate = next((item for item in reversed(record) if isinstance(item, (int, float))), None)
        else:
            candidate = None
        if isinstance(candidate, (int, float)):
            values.append(abs(float(candidate)))

    return max(values) if values else None


def failed_check_names(normalized: dict[str, Any]) -> list[str]:
    """Names of BRAIN checks that came back FAIL — useful context for the refiner LLM."""
    raw = normalized.get("raw_checks") or {}
    return sorted(
        name
        for name, entry in raw.items()
        if isinstance(entry, dict) and str(entry.get("result", "")).upper() == "FAIL"
    )
