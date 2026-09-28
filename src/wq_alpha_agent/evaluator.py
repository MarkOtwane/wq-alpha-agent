from __future__ import annotations

from typing import Any

from .models import Evaluation, GateResult


def _lookup(result: dict[str, Any], *keys: str, default: Any = None) -> Any:
    current: Any = result
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
    return current


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"true", "passed", "pass", "ok"}
    return bool(value)


class GateEvaluator:
    def evaluate(self, result: dict[str, Any]) -> Evaluation:
        alpha_id = str(result.get("alpha_id") or result.get("id") or "unknown")
        turnover = _lookup(result, "metrics", "turnover", default=result.get("turnover"))
        sharpe = _lookup(result, "metrics", "sharpe", default=result.get("sharpe"))
        fitness = _lookup(result, "metrics", "fitness", default=result.get("fitness"))
        sub_universe = _lookup(result, "metrics", "sub_universe_sharpe", default=result.get("sub_universe_sharpe"))
        weight_ok = _lookup(result, "checks", "weight_distribution", default=result.get("weight_distribution"))
        eligible = _lookup(result, "checks", "competition_eligibility", default=result.get("competition_eligibility"))
        self_corr = _lookup(result, "checks", "self_correlation", default=result.get("self_correlation"))

        gates = [
            GateResult("turnover_min", turnover is not None and float(turnover) > 0.01, turnover, "> 1%"),
            GateResult("turnover_max", turnover is not None and float(turnover) < 0.70, turnover, "< 70%"),
            GateResult("weight_distribution", _to_bool(weight_ok), weight_ok, "Well distributed"),
            GateResult("competition_eligibility", _to_bool(eligible), eligible, "Matches at least one competition"),
            GateResult("sharpe", sharpe is not None and float(sharpe) >= 1.25, sharpe, ">= 1.25"),
            GateResult("fitness", fitness is not None and float(fitness) >= 1.0, fitness, ">= 1.0"),
            GateResult("sub_universe_sharpe", sub_universe is not None and float(sub_universe) >= 0.01, sub_universe, ">= 0.01"),
            GateResult("self_correlation", self_corr is not None and float(self_corr) < 0.70, self_corr, "< 0.70"),
        ]
        all_passed = all(gate.passed for gate in gates)
        next_action = self._recommend_next_action(gates)
        summary = "; ".join(f"{gate.name}={'pass' if gate.passed else 'fail'}({gate.value})" for gate in gates)
        return Evaluation(alpha_id=alpha_id, all_passed=all_passed, gates=gates, raw_result=result, summary=summary, next_action=next_action)

    @staticmethod
    def _recommend_next_action(gates: list[GateResult]) -> str:
        gate_map = {gate.name: gate for gate in gates}
        sharpe_ok = gate_map["sharpe"].passed
        fitness_ok = gate_map["fitness"].passed
        turnover_low = not gate_map["turnover_min"].passed
        turnover_high = not gate_map["turnover_max"].passed
        corr_gate = gate_map["self_correlation"]
        # A missing value means BRAIN has not finished computing gate 8 yet — that is
        # not evidence of family overlap, so it must not trigger a family switch.
        corr_pending = corr_gate.value is None
        corr_too_high = not corr_gate.passed and not corr_pending

        if corr_too_high:
            return "Change family or re-time the same expression to break self-correlation."
        if corr_pending and sharpe_ok and fitness_ok:
            return "IS gates look clear; re-check self-correlation once BRAIN finishes computing it."
        if sharpe_ok and (not fitness_ok or turnover_high):
            return "Keep the signal and sweep decay/truncation before changing the expression."
        if turnover_low:
            return "Lower decay so the signal trades often enough."
        if not sharpe_ok:
            return "Change the expression family or strengthen the signal structure."
        return "Refine the leading candidate and re-run a focused simulation."
