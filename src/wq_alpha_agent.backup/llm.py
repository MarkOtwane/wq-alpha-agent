from __future__ import annotations

import json
from typing import Any

import requests

from .context import PromptContext
from .models import AlphaIdea, DEFAULT_SETTINGS, Evaluation, normalize_settings


SYSTEM_PROMPT = """
You are a WorldQuant BRAIN alpha assistant.
Only use operators present in the provided operator list.
Avoid close family overlap with submitted alphas.
Return strict JSON only.
""".strip()


# Settings are part of the alpha, not a fixed backdrop. The evaluator's
# next_action often asks for a decay/truncation sweep, so the refiner has to be
# told explicitly that tuning them counts as a refinement.
REFINE_INSTRUCTIONS = """
Refine the candidate based on the evaluation and prior iterations.
You may change the EXPRESSION, the SETTINGS, or both. Tuning settings alone is a
valid refinement — decay, truncation, neutralization, universe and delay all move
the gates. Follow the OS-biased ranges in CLAUDE.md Section 4.2.
Settings keys must use exactly this spelling and casing: instrumentType, region,
universe, delay, neutralization, decay, truncation, pasteurization, unitHandling,
nanHandling, language, testPeriod, visualization. Enum values are UPPERCASE.
Explain what you changed and why in refinement_rationale.

ORDER OF WORK — when self-correlation AND another gate both need fixing, fix
SELF-CORRELATION FIRST, and overshoot it. Drive correlation to about 0.64 or
below, ignoring fitness while you do it. Only then recover the other gate with
settings and constants. The margin you bought is the budget phase two spends.
Aiming for a bare 0.699 pass leaves nothing to spend and strands the alpha.

This produced the best alpha of the book: phase one took correlation to 0.633 at
fitness 0.91; phase two then pushed decay to 18, which raised fitness AND dropped
correlation to 0.585; the remaining margin paid for restoring a component weight
from 0.5 to 1.0, ending at fitness 1.05 with correlation 0.654. Fixing fitness
first would have stopped at the first marginal correlation pass.

NEAR-MISS RULE — check this before anything else. If only 1 or 2 gates fail AND
each failing value is within about 15% of its cutoff (e.g. fitness 0.88 vs 1.0,
self-correlation 0.72 vs 0.70), the expression is already right and the SETTINGS
are wrong. Do NOT rewrite the expression — that discards a working signal. Change
one parameter per iteration, in this order, based on measured effects:

  fitness failing, close    -> Test these; none is reliable on its own.
                              a. DECAY. Non-monotonic with a peak that differs by
                                 alpha: one peaked at 12 (0.41/0.74/0.88/0.92/0.88
                                 for 0/3/6/12/20), another at 18 (0.76/0.91/0.95/
                                 0.94/0.92/0.90 for 6/12/18/24/30/40). Sweep both
                                 directions and keep going while it improves.
                              b. NEUTRALIZATION one step coarser (subindustry ->
                                 sector). Helped twice (0.92 -> 1.10, 0.92 -> 1.06)
                                 and HURT twice (1.00 -> 0.90, 0.91 -> 0.86). Worth
                                 one test, never assume it helps.
                              c. the signed_power exponent. Moves SHARPE, not
                                 returns. Below 0.01 it suppresses risk-adjusted
                                 return; 0.3 is the tested default. Measured
                                 0.0027 -> 0.3 lifted fitness 0.88 -> 1.01.
                              d. any numeric CONSTANT inside the expression, e.g.
                                 the weight on a component. Sweeping one from 0.5
                                 to 1.0 moved fitness 0.95 -> 1.05. Treat these as
                                 parameters, not as fixed structure.
  turnover too high         -> raise decay.
  weight distribution       -> tighten truncation. Otherwise truncation is inert:
                               0.05 and 0.08 gave identical results, so do not
                               spend an iteration on it.
  universe                  -> TOP1000 LOWERED fitness here (0.92 -> 0.82) but also
                               lowered correlation (0.6548 -> 0.6124). Use it for
                               correlation, not for fitness.

Remember fitness = sharpe * sqrt(returns / turnover). Most parameters move two of
those terms in opposite directions, so predict all three before proposing a change,
and state the margin on every gate that currently passes — a change that fixes one
gate and breaks another is not progress. If both directions of a parameter make
things worse, that parameter is at its optimum: say so and move to the next lever.
Only once every parameter is exhausted should you change the expression.

WHEN SELF-CORRELATION IS THE ONLY FAILING GATE, do not tune decay, truncation or
window lengths — those barely move correlation. Correlation is driven by WHICH
SIGNAL you trade, not how you smooth it. Ranked by how much they actually move it:

FIRST check how strong the current alpha is. If Sharpe is already above 1.8 and
Fitness above 1.2, DO NOT change the input construction or the family — that
throws away a rare, genuinely strong signal, and the untapped families in this
book have repeatedly come back with Fitness below 0.5. In that case use levers
2 and 4 below only, and change one thing at a time so the correlation effect is
attributable. Reach for lever 1 only when the alpha is weak anyway.

1. Change the input construction entirely. The submitted book is saturated with
   intraday range-location geometry ((open-close), (high-close), (close-low) over
   (high-low)) and with returns-reversal. Untapped constructions from CLAUDE.md
   Section 4.5, use these first:
   - Garman-Klass / Parkinson / Rogers-Satchell volatility estimators
   - Bollinger band position
   - overnight vs intraday return decomposition (ts_delay(open,0) vs close)
   - MAX effect (Bali-Cakici-Whitelaw): ts_max of daily returns
   - cross-sectional dispersion
   - accruals
2. Change the grouping. Swapping neutralization or the group inside
   group_neutralize / group_mean / group_rank between sector, industry and
   subindustry changes the residual materially.
3. Change the direction of the signal (sign flip) or the holding horizon by a
   large factor (5d vs 60d), not a small tweak.
4. Change the confirmation leg — replace volume confirmation with something
   orthogonal, or drop it entirely.

Keep whatever is already passing: do not sacrifice Sharpe or Fitness to chase
correlation. Aim to hold Sharpe above 1.5 while bringing correlation under 0.65,
so there is headroom rather than a marginal pass.
""".strip()


# Gemini does not reliably wrap the result in {"idea": {...}} — it often returns
# the alpha object directly, or a one-item "ideas" list. A KeyError here burns a
# whole refinement round, so accept every shape it actually produces.
def _extract_idea(payload: dict[str, Any]) -> dict[str, Any]:
    if isinstance(payload.get("idea"), dict):
        return payload["idea"]
    ideas = payload.get("ideas")
    if isinstance(ideas, list) and ideas and isinstance(ideas[0], dict):
        return ideas[0]
    if "expression" in payload:
        return payload
    raise ValueError(f"Model returned no usable idea. Keys: {sorted(payload)}")


def _feedback_block(feedback: str) -> str:
    """Rejections are only useful to the model if they come back as input."""
    if not feedback:
        return ""
    return (
        "Your previous attempt was REJECTED before it reached BRAIN:\n"
        f"{feedback}\n"
        "Produce a materially different candidate that avoids this rejection.\n"
    )


class LlmGateway:
    def generate_ideas(self, context: PromptContext, count: int) -> list[AlphaIdea]:
        raise NotImplementedError

    def refine_alpha(
        self,
        context: PromptContext,
        evaluation: Evaluation,
        history: list[dict[str, Any]],
        feedback: str = "",
    ) -> AlphaIdea:
        raise NotImplementedError


class OpenAICompatibleGateway(LlmGateway):
    def __init__(self, api_base: str, api_key: str, model: str, site_url: str = "", site_name: str = "") -> None:
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.site_url = site_url
        self.site_name = site_name

    def generate_ideas(self, context: PromptContext, count: int) -> list[AlphaIdea]:
        payload = self._chat(
            user_prompt=(
                f"Generate {count} candidate alphas from underused families.\n"
                "Output JSON with key 'ideas', a list of objects containing "
                "expression, family, rationale, novelty_rationale, refinement_rationale, settings."
            ),
            context=context,
        )
        ideas = payload.get("ideas", [])
        return [self._coerce_idea(item) for item in ideas]

    def refine_alpha(
        self,
        context: PromptContext,
        evaluation: Evaluation,
        history: list[dict[str, Any]],
        feedback: str = "",
    ) -> AlphaIdea:
        payload = self._chat(
            user_prompt=(
                f"{REFINE_INSTRUCTIONS}\n"
                f"Evaluation: {json.dumps(evaluation.to_dict())}\n"
                f"History: {json.dumps(history)}\n"
                f"{_feedback_block(feedback)}"
                "Output one JSON object with key 'idea'."
            ),
            context=context,
        )
        return self._coerce_idea(_extract_idea(payload))

    def _chat(self, user_prompt: str, context: PromptContext) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.site_url:
            headers["HTTP-Referer"] = self.site_url
        if self.site_name:
            headers["X-Title"] = self.site_name
        body = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"{user_prompt}\n\n"
                        f"CLAUDE.md:\n{context.claude}\n\n"
                        f"memory.md:\n{context.memory}\n\n"
                        f"submitted-alphas.md:\n{context.submitted_alphas}\n\n"
                        f"wq-brain-operators.md:\n{context.operators}"
                    ),
                },
            ],
        }
        response = requests.post(f"{self.api_base}/chat/completions", headers=headers, json=body, timeout=120)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return json.loads(content)

    @staticmethod
    def _coerce_idea(item: dict[str, Any]) -> AlphaIdea:
        settings = normalize_settings(item.get("settings"))
        return AlphaIdea(
            expression=item["expression"],
            family=item.get("family", "other"),
            rationale=item.get("rationale", ""),
            novelty_rationale=item.get("novelty_rationale", ""),
            refinement_rationale=item.get("refinement_rationale", ""),
            settings=settings,
        )


class OllamaGateway(LlmGateway):
    def __init__(self, api_base: str, model: str) -> None:
        self.api_base = api_base.rstrip("/")
        self.model = model

    def generate_ideas(self, context: PromptContext, count: int) -> list[AlphaIdea]:
        payload = self._chat(context, f"Generate {count} candidate alpha ideas as JSON with key 'ideas'.")
        return [OpenAICompatibleGateway._coerce_idea(item) for item in payload.get("ideas", [])]

    def refine_alpha(
        self,
        context: PromptContext,
        evaluation: Evaluation,
        history: list[dict[str, Any]],
        feedback: str = "",
    ) -> AlphaIdea:
        payload = self._chat(
            context,
            f"{REFINE_INSTRUCTIONS}\n"
            f"Evaluation: {json.dumps(evaluation.to_dict())}\n"
            f"History: {json.dumps(history)}\n"
            f"{_feedback_block(feedback)}"
            "Return JSON with key 'idea'.",
        )
        return OpenAICompatibleGateway._coerce_idea(_extract_idea(payload))

    def _chat(self, context: PromptContext, prompt: str) -> dict[str, Any]:
        body = {
            "model": self.model,
            "format": "json",
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"{prompt}\n\nCLAUDE.md:\n{context.claude}\n\nmemory.md:\n{context.memory}\n\n"
                        f"submitted-alphas.md:\n{context.submitted_alphas}\n\nwq-brain-operators.md:\n{context.operators}"
                    ),
                },
            ],
        }
        response = requests.post(f"{self.api_base}/chat", json=body, timeout=120)
        response.raise_for_status()
        content = response.json()["message"]["content"]
        return json.loads(content)


def build_gateway(provider: str, api_base: str, api_key: str, model: str, site_url: str = "", site_name: str = "") -> LlmGateway:
    provider_name = provider.lower()
    if provider_name == "ollama":
        base = api_base or "http://localhost:11434/api"
        return OllamaGateway(base, model)
    return OpenAICompatibleGateway(api_base, api_key, model, site_url=site_url, site_name=site_name)
