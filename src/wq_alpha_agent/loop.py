"""The research loop: generate -> simulate -> evaluate -> refine, until 8/8 or budget out.

Deliberately never submits. Reaching 8/8 ends the loop with a ready-to-submit report;
sending the alpha to BRAIN stays a separate, explicitly confirmed CLI command.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .brain import BrainClient, BrainError
from .context import PromptContext
from .evaluator import GateEvaluator
from .guard import AlphaGuard
from .llm import LlmGateway
from .models import AlphaIdea, Evaluation, IterationRecord
from .normalize import extract_self_correlation, failed_check_names, normalize_alpha
from .record import append_submitted_alpha
from .store import ExperimentStore


Reporter = Callable[[str], None]

STATUS_READY = "ready"
STATUS_EXHAUSTED = "exhausted"
STATUS_NO_CANDIDATES = "no_candidates"


def gates_passed(evaluation: Evaluation) -> int:
    return sum(1 for gate in evaluation.gates if gate.passed)


SELF_CORRELATION_LIMIT = 0.70


def score(evaluation: Evaluation) -> tuple[int, float, float]:
    """Rank by gates passed, then by how close the blocking gate is to passing.

    Ranking ties on fitness alone kept a 1.35-fitness alpha at correlation 0.762
    over a 1.05-fitness one at 0.7036 — the second was four thousandths from
    submittable. When correlation is what blocks, nearness to the limit is the
    thing that matters, so it outranks fitness.
    """
    fitness = 0.0
    correlation_excess = 0.0
    for gate in evaluation.gates:
        if gate.name == "fitness" and isinstance(gate.value, (int, float)):
            fitness = float(gate.value)
        if gate.name == "self_correlation" and not gate.passed and isinstance(gate.value, (int, float)):
            correlation_excess = float(gate.value) - SELF_CORRELATION_LIMIT
    return gates_passed(evaluation), -correlation_excess, fitness


@dataclass(slots=True)
class LoopOutcome:
    status: str
    best_idea: AlphaIdea | None
    best_evaluation: Evaluation | None
    history: list[IterationRecord] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        return self.status == STATUS_READY

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "gates_passed": gates_passed(self.best_evaluation) if self.best_evaluation else 0,
            "best_idea": self.best_idea.to_dict() if self.best_idea else None,
            "best_evaluation": self.best_evaluation.to_dict() if self.best_evaluation else None,
            "iterations": [record.to_dict() for record in self.history],
        }


class ResearchLoop:
    def __init__(
        self,
        llm: LlmGateway,
        brain: BrainClient,
        guard: AlphaGuard,
        evaluator: GateEvaluator,
        store: ExperimentStore,
        context: PromptContext,
        report: Reporter | None = None,
        submitted_alphas_path: Path | None = None,
    ) -> None:
        self.submitted_alphas_path = submitted_alphas_path
        self.llm = llm
        self.brain = brain
        self.guard = guard
        self.evaluator = evaluator
        self.store = store
        self.context = context
        self.report = report or (lambda message: None)

    # ------------------------------------------------------------------ run

    def run(
        self,
        max_iterations: int = 4,
        candidate_count: int = 3,
        family_limit: int = 2,
        max_refine_failures: int = 5,
        seed_expression: str | None = None,
    ) -> LoopOutcome:
        history: list[IterationRecord] = []

        if seed_expression:
            self.report("Seeding from the supplied expression; skipping idea generation.")
            candidates = self.seed_from_expression(seed_expression, family_limit=family_limit)
        else:
            self.report(f"Requesting {candidate_count} candidate alphas from the model...")
            candidates = self.generate_candidates(candidate_count, family_limit=family_limit)
        if not candidates:
            self.report("No candidate survived the operator/novelty guard.")
            return LoopOutcome(STATUS_NO_CANDIDATES, None, None, history)

        best_idea: AlphaIdea | None = None
        best_evaluation: Evaluation | None = None
        iteration = 0

        # Seed round — simulate every candidate, keep the strongest.
        for candidate in candidates:
            iteration += 1
            record = self._simulate_and_evaluate(iteration, candidate)
            if record is None:
                continue
            history.append(record)
            if record.evaluation.all_passed:
                return self._ready(record, history)
            if best_evaluation is None or score(record.evaluation) > score(best_evaluation):
                best_idea, best_evaluation = record.idea, record.evaluation

        if best_evaluation is None or best_idea is None:
            self.report("Every seed candidate failed to simulate.")
            return LoopOutcome(STATUS_NO_CANDIDATES, None, None, history)

        self.report(f"Best seed scores {gates_passed(best_evaluation)}/8. Starting refinement...")

        # Refinement rounds against the leading candidate.
        #
        # max_iterations <= 0 means run until 8/8. A rejected or failed refinement
        # no longer ends the run: the reason is fed back to the model so the next
        # attempt can avoid it, and only the simulation budget is consumed.
        # max_refine_failures still stops a genuinely stuck run — a dead API key or
        # a guard the model cannot satisfy would otherwise spin forever.
        unlimited = max_iterations <= 0
        simulations_left = max_iterations
        failures = 0
        feedback = ""

        if unlimited:
            self.report("Refining without an iteration cap — runs until 8/8 or refinement stalls.")

        while unlimited or simulations_left > 0:
            refined, reason = self._refine(best_evaluation, history, family_limit, feedback)
            if refined is None:
                failures += 1
                feedback = reason
                if failures >= max_refine_failures:
                    self.report(f"Refinement failed {failures} times in a row. Stopping.")
                    break
                self.report(f"Retrying refinement ({failures}/{max_refine_failures}) with the reason fed back.")
                continue

            iteration += 1
            record = self._simulate_and_evaluate(iteration, refined)
            if record is None:
                failures += 1
                feedback = "The previous expression failed to simulate on BRAIN. Check operator arity and settings."
                if failures >= max_refine_failures:
                    self.report(f"Simulation failed {failures} times in a row. Stopping.")
                    break
                continue

            failures = 0
            feedback = ""
            if not unlimited:
                simulations_left -= 1
            history.append(record)

            if record.evaluation.all_passed:
                return self._ready(record, history)
            if score(record.evaluation) > score(best_evaluation):
                best_idea, best_evaluation = record.idea, record.evaluation
                self.report(f"New best: {gates_passed(best_evaluation)}/8 gates.")

        self.report(f"Budget exhausted. Best reached {gates_passed(best_evaluation)}/8 gates.")
        return LoopOutcome(STATUS_EXHAUSTED, best_idea, best_evaluation, history)

    # -------------------------------------------------------------- helpers

    def seed_from_expression(self, expression: str, family_limit: int) -> list[AlphaIdea]:
        """Start from an alpha the user already has, instead of asking the model for one."""
        idea = AlphaIdea(
            expression=expression,
            family="other",  # prepare_idea overwrites this with the inferred family
            rationale="User-supplied seed alpha.",
        )
        try:
            return [self.guard.prepare_idea(idea, family_limit=family_limit)]
        except ValueError as exc:
            self.report(f"Seed expression rejected — {exc}")
            return []

    def generate_candidates(self, count: int, family_limit: int) -> list[AlphaIdea]:
        try:
            ideas = self.llm.generate_ideas(self.context, count)
        except Exception as exc:  # noqa: BLE001 - surface provider errors verbatim
            self.report(f"Idea generation failed: {exc}")
            return []

        accepted: list[AlphaIdea] = []
        for idea in ideas:
            try:
                accepted.append(self.guard.prepare_idea(idea, family_limit=family_limit))
            except ValueError as exc:
                self.report(f"Rejected before simulating — {exc}\n    {idea.expression}")
        return accepted

    def _refine(
        self,
        evaluation: Evaluation,
        history: list[IterationRecord],
        family_limit: int,
        feedback: str = "",
    ) -> tuple[AlphaIdea | None, str]:
        """Returns (idea, reason). On failure the reason becomes the next prompt's feedback."""
        compact_history = [
            {
                "iteration": record.iteration,
                "expression": record.idea.expression,
                "settings": record.idea.settings,
                "gates_passed": gates_passed(record.evaluation),
                "summary": record.evaluation.summary,
            }
            for record in history[-4:]
        ]
        try:
            refined = self.llm.refine_alpha(self.context, evaluation, compact_history, feedback)
        except Exception as exc:  # noqa: BLE001
            self.report(f"Refinement call failed: {exc}")
            return None, f"The refinement request errored: {exc}"

        try:
            return self.guard.prepare_idea(refined, family_limit=family_limit), ""
        except ValueError as exc:
            self.report(f"Refined candidate rejected — {exc}\n    {refined.expression}")
            return None, f"{exc}\nRejected expression: {refined.expression}"

    def _simulate_and_evaluate(self, iteration: int, idea: AlphaIdea) -> IterationRecord | None:
        self.report(f"[{iteration}] Simulating: {idea.expression}")
        try:
            alpha = self.brain.simulate(idea)
        except BrainError as exc:
            self.report(f"[{iteration}] Simulation failed: {exc}")
            return None

        alpha_id = str(alpha.get("id") or "unknown")
        correlation = self._fetch_correlation(alpha_id)
        normalized = normalize_alpha(alpha, self_correlation=correlation)
        evaluation = self.evaluator.evaluate(normalized)

        record = IterationRecord(iteration=iteration, idea=idea, evaluation=evaluation)
        self.store.write_iteration(record)

        flagged = failed_check_names(normalized)
        detail = f" | BRAIN flagged {', '.join(flagged)}" if flagged else ""
        self.report(f"[{iteration}] alpha {alpha_id}: {gates_passed(evaluation)}/8 gates{detail}")
        self.report(f"[{iteration}] Next: {evaluation.next_action}")
        return record

    def _fetch_correlation(self, alpha_id: str) -> float | None:
        """Gate 8 lives on a separate endpoint and is computed asynchronously."""
        if self.brain.is_mock or alpha_id == "unknown":
            return None
        try:
            payload = self.brain.fetch_self_correlation(alpha_id)
        except BrainError as exc:
            self.report(f"Self-correlation unavailable for {alpha_id}: {exc}")
            return None
        return extract_self_correlation(payload)

    def _ready(self, record: IterationRecord, history: list[IterationRecord]) -> LoopOutcome:
        self.report(f"All 8 gates passed on alpha {record.evaluation.alpha_id}.")
        self.store.write_summary(record.evaluation)
        self._record_winner(record)
        return LoopOutcome(STATUS_READY, record.idea, record.evaluation, history)

    def _record_winner(self, record: IterationRecord) -> None:
        """Log the 8/8 alpha so the guard treats it as a hazard on the next run."""
        if self.submitted_alphas_path is None:
            return
        written, message = append_submitted_alpha(
            self.submitted_alphas_path,
            record.idea.expression,
            record.evaluation,
            record.idea.settings,
        )
        self.report(message if written else f"Not recorded — {message}")
