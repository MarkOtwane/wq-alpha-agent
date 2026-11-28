from __future__ import annotations

import argparse
import json
from datetime import datetime
from zoneinfo import ZoneInfo
from pprint import pprint

from .brain import BrainClient, BrainConfig, BrainError
from .config import Settings
from .context import build_prompt_context, extract_verified_operators
from .evaluator import GateEvaluator
from .guard import AlphaGuard
from .llm import build_gateway
from .loop import ResearchLoop
from .models import AlphaIdea, Evaluation, GateResult, normalize_settings
from .normalize import extract_self_correlation, normalize_alpha
from .store import ExperimentStore
from .record import append_submitted_alpha


def build_services() -> tuple[Settings, BrainClient, AlphaGuard, GateEvaluator, ExperimentStore, object]:
    settings = Settings.load()
    settings.ensure_log_dir()
    context = build_prompt_context(
        settings.claude_path,
        settings.memory_path,
        settings.submitted_alphas_path,
        settings.operators_path,
    )
    verified_operators = extract_verified_operators(context.operators)
    guard = AlphaGuard(context.submitted_alphas, verified_operators)
    llm = build_gateway(
        settings.llm_provider,
        settings.llm_api_base,
        settings.llm_api_key,
        settings.llm_model,
        settings.llm_site_url,
        settings.llm_site_name,
    )
    brain = BrainClient(
        BrainConfig(
            email=settings.brain_email,
            password=settings.brain_password,
            platform_url=settings.brain_platform_url,
            api_url=settings.brain_api_url,
            login_path=settings.brain_login_path,
            simulation_path=settings.brain_simulation_path,
            alpha_path=settings.brain_alpha_path,
            timeout_seconds=settings.brain_timeout_seconds,
            poll_seconds=settings.brain_poll_seconds,
            mock_result_path=settings.brain_mock_result_path,
        )
    )
    store = ExperimentStore(settings.log_dir)
    return settings, brain, guard, GateEvaluator(), store, context


def cmd_provider_test() -> int:
    settings = Settings.load()
    print(f"provider={settings.llm_provider}")
    print(f"model={settings.llm_model}")
    print(f"api_base={settings.llm_api_base}")
    if settings.llm_provider.lower() != "ollama" and not settings.llm_api_key:
        raise SystemExit("Missing WQ_LLM_API_KEY.")
    print("Provider configuration looks usable.")
    return 0


def cmd_brain_auth_check() -> int:
    _, brain, _, _, _, _ = build_services()
    pprint(brain.auth_check())
    return 0


def parse_setting_overrides(pairs: list[str]) -> dict[str, object]:
    """Turn --setting decay=20 into {"decay": 20}, coercing to the obvious type."""
    overrides: dict[str, object] = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--setting expects KEY=VALUE, got {pair!r}")
        key, _, raw = pair.partition("=")
        key, raw = key.strip(), raw.strip()
        value: object
        if raw.lower() in {"true", "false"}:
            value = raw.lower() == "true"
        else:
            try:
                value = int(raw)
            except ValueError:
                try:
                    value = float(raw)
                except ValueError:
                    value = raw
        overrides[key] = value
    return overrides


def cmd_brain_simulate(expression: str, family_limit: int, settings_overrides: list[str]) -> int:
    _, brain, guard, evaluator, store, _ = build_services()
    idea = guard.prepare_idea(
        AlphaIdea(expression=expression, family="other", rationale="CLI manual simulation"),
        family_limit=family_limit,
    )
    overrides = parse_setting_overrides(settings_overrides)
    if overrides:
        idea.settings = normalize_settings({**idea.settings, **overrides})
        print(f"Settings overrides: {overrides}")
    alpha = brain.simulate(idea)
    alpha_id = str(alpha.get("id") or "unknown")

    correlation = None
    if not brain.is_mock and alpha_id != "unknown":
        try:
            correlation = extract_self_correlation(brain.fetch_self_correlation(alpha_id))
        except BrainError as exc:
            print(f"Self-correlation unavailable: {exc}")

    evaluation = evaluator.evaluate(normalize_alpha(alpha, self_correlation=correlation))
    store.write_summary(evaluation)
    if evaluation.all_passed:
        from .models import IterationRecord
        store.write_ready_candidate(IterationRecord(1, idea, evaluation))
        print(f"Qualified alpha {alpha_id} added to the Unsubmitted queue.")
    print(json.dumps(evaluation.to_dict(), indent=2))
    return 0 if evaluation.all_passed else 2


def cmd_idea(count: int, family_limit: int) -> int:
    _, _, guard, _, _, context = build_services()
    settings = Settings.load()
    llm = build_gateway(
        settings.llm_provider,
        settings.llm_api_base,
        settings.llm_api_key,
        settings.llm_model,
        settings.llm_site_url,
        settings.llm_site_name,
    )
    ideas = [guard.prepare_idea(idea, family_limit=family_limit) for idea in llm.generate_ideas(context, count)]
    print(json.dumps([idea.to_dict() for idea in ideas], indent=2))
    return 0


def cmd_loop(
    max_iterations: int,
    candidate_count: int,
    family_limit: int,
    max_refine_failures: int,
    seed_expression: str | None,
    no_record: bool,
) -> int:
    settings, brain, guard, evaluator, store, context = build_services()
    llm = build_gateway(
        settings.llm_provider,
        settings.llm_api_base,
        settings.llm_api_key,
        settings.llm_model,
        settings.llm_site_url,
        settings.llm_site_name,
    )
    loop = ResearchLoop(
        llm,
        brain,
        guard,
        evaluator,
        store,
        context,
        report=print,
        submitted_alphas_path=None if no_record else settings.submitted_alphas_path,
    )
    outcome = loop.run(
        max_iterations=max_iterations,
        candidate_count=candidate_count,
        family_limit=family_limit,
        max_refine_failures=max_refine_failures,
        seed_expression=seed_expression,
    )

    print("\n" + json.dumps(outcome.to_dict(), indent=2))
    if outcome.all_passed and outcome.best_evaluation:
        print(
            f"\nReady to submit: alpha {outcome.best_evaluation.alpha_id}\n"
            f"  wq-agent submit-ready --alpha-id {outcome.best_evaluation.alpha_id} "
            f"--confirm {settings.brain_submit_confirm_phrase}"
        )
        return 0
    return 2


def _official_check_failures(payload: dict) -> list[str]:
    block = payload.get("is") or payload
    checks = block.get("checks") or []
    by_name = {
        str(item.get("name", "")).upper(): str(item.get("result", "")).upper()
        for item in checks if isinstance(item, dict)
    }
    required = {
        "LOW_SHARPE", "LOW_FITNESS", "LOW_TURNOVER", "HIGH_TURNOVER",
        "CONCENTRATED_WEIGHT", "LOW_SUB_UNIVERSE_SHARPE",
        "SELF_CORRELATION", "MATCHES_COMPETITION",
    }
    return [f"{name}={by_name.get(name, 'MISSING')}" for name in sorted(required)
            if by_name.get(name) != "PASS"]


def _evaluation_from_dict(data: dict) -> Evaluation:
    gates = [GateResult(**item) for item in data.get("gates", [])]
    return Evaluation(
        alpha_id=str(data.get("alpha_id", "unknown")),
        all_passed=bool(data.get("all_passed")),
        gates=gates,
        raw_result=data.get("raw_result", {}),
        summary=str(data.get("summary", "")),
        next_action=str(data.get("next_action", "")),
    )


def cmd_submit_ready(alpha_id: str, confirm: str) -> int:
    settings, brain, _, _, store, _ = build_services()
    if confirm != settings.brain_submit_confirm_phrase:
        raise SystemExit("Submit blocked: confirmation phrase does not match.")

    candidates = store.read_ready_candidates()
    candidate = candidates.get(alpha_id)
    if not candidate or candidate.get("status") != "UNSUBMITTED":
        raise SystemExit(
            f"Submit blocked: alpha {alpha_id} is not in the local Unsubmitted queue. "
            "Only locally qualified candidates can be submitted."
        )
    evaluation_data = candidate.get("evaluation") or {}
    if not evaluation_data.get("all_passed"):
        raise SystemExit("Submit blocked: the saved local evaluation is not 8/8.")

    ledger = store.read_ledger()
    if ledger.get("in_flight"):
        pending = ledger["in_flight"]
        raise SystemExit(
            f"Submit blocked: submission {pending.get('alpha_id')} has an unresolved outcome. "
            "Check its status in BRAIN before any further submission; never repeat an uncertain POST."
        )

    today = datetime.now(ZoneInfo("Africa/Nairobi")).date().isoformat()
    successful_today = [
        item for item in ledger.get("submissions", [])
        if item.get("date_eat") == today and item.get("status") == "CONFIRMED_SUCCESS"
    ]
    if len(successful_today) >= 5:
        raise SystemExit(
            f"Daily limit reached: 5 confirmed successful submissions already recorded for {today} EAT. "
            "Simulations remain unlimited; try again after midnight Kenya time."
        )

    # Recheck BRAIN's official checks immediately before the irreversible action.
    official = brain.fetch_alpha_checks(alpha_id)
    failures = _official_check_failures(official)
    if failures:
        raise SystemExit("Submit blocked: BRAIN official checks are not all PASS: " + ", ".join(failures))

    # Durable write-ahead marker: any interruption after this point blocks another
    # submission until the user reconciles the first alpha in BRAIN.
    ledger["in_flight"] = {
        "alpha_id": alpha_id,
        "started_at_eat": datetime.now(ZoneInfo("Africa/Nairobi")).isoformat(),
        "status": "OUTCOME_UNRESOLVED",
    }
    store.write_ledger(ledger)

    try:
        result = brain.submit_alpha(alpha_id)
    except Exception as exc:
        print(f"Submission outcome is unresolved; no retry was made. {exc}")
        print(f"Check alpha {alpha_id} in BRAIN before proceeding. Ledger remains locked.")
        return 3

    status = str(result.get("status", "")).upper() if isinstance(result, dict) else ""
    if status not in {"SUBMITTED", "ACTIVE", "COMPLETE", "COMPLETED", "DONE"}:
        print("BRAIN did not provide an explicit confirmed-success status.")
        print(json.dumps(result, indent=2))
        print("The submission ledger remains locked to prevent a duplicate.")
        return 3

    now = datetime.now(ZoneInfo("Africa/Nairobi"))
    # Mark the candidate first. If the process stops mid-write, the still-present
    # in-flight ledger blocks further submissions and this alpha cannot be resubmitted.
    candidate["status"] = "SUBMITTED"
    candidate["submitted_at_eat"] = now.isoformat()
    candidates[alpha_id] = candidate
    store._write_json_atomic(store.ready_path, candidates)

    ledger.setdefault("submissions", []).append({
        "alpha_id": alpha_id,
        "date_eat": now.date().isoformat(),
        "confirmed_at_eat": now.isoformat(),
        "status": "CONFIRMED_SUCCESS",
        "brain_status": status,
    })
    ledger["in_flight"] = None
    store.write_ledger(ledger)

    evaluation = _evaluation_from_dict(evaluation_data)
    written, message = append_submitted_alpha(
        settings.submitted_alphas_path,
        candidate["expression"],
        evaluation,
        candidate.get("settings", {}),
    )
    print(json.dumps(result, indent=2))
    print(f"Submission confirmed. {message if written else 'Note: ' + message}")
    print(f"Confirmed successful submissions today (EAT): {len(successful_today) + 1}/5")
    return 0


def cmd_reconcile_submission(alpha_id: str, confirmed_success: bool) -> int:
    """Resolve a previously uncertain one-shot POST after checking BRAIN manually."""
    settings = Settings.load()
    settings.ensure_log_dir()
    store = ExperimentStore(settings.log_dir)
    ledger = store.read_ledger()
    pending = ledger.get("in_flight")
    if not pending or pending.get("alpha_id") != alpha_id:
        raise SystemExit(f"No unresolved submission for alpha {alpha_id}.")
    candidates = store.read_ready_candidates()
    candidate = candidates.get(alpha_id)
    if not candidate:
        raise SystemExit("Candidate record is missing; refusing to alter the ledger.")

    now = datetime.now(ZoneInfo("Africa/Nairobi"))
    if confirmed_success:
        candidate["status"] = "SUBMITTED"
        candidate["submitted_at_eat"] = now.isoformat()
        candidates[alpha_id] = candidate
        store._write_json_atomic(store.ready_path, candidates)
        ledger.setdefault("submissions", []).append({
            "alpha_id": alpha_id,
            "date_eat": now.date().isoformat(),
            "confirmed_at_eat": now.isoformat(),
            "status": "CONFIRMED_SUCCESS",
            "brain_status": "MANUALLY_RECONCILED",
        })
        evaluation = _evaluation_from_dict(candidate["evaluation"])
        written, message = append_submitted_alpha(
            settings.submitted_alphas_path, candidate["expression"],
            evaluation, candidate.get("settings", {}),
        )
        print(f"Marked as confirmed successful. {message}")
    else:
        print("Marked as not submitted; the candidate remains Unsubmitted.")
    ledger["in_flight"] = None
    store.write_ledger(ledger)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wq-agent", description="WorldQuant BRAIN alpha research loop")
    subparsers = parser.add_subparsers(dest="command", required=True)

    providers = subparsers.add_parser("providers", help="Provider utilities")
    providers_sub = providers.add_subparsers(dest="providers_command", required=True)
    providers_sub.add_parser("test", help="Validate provider configuration")

    brain = subparsers.add_parser("brain", help="BRAIN API utilities")
    brain_sub = brain.add_subparsers(dest="brain_command", required=True)
    brain_sub.add_parser("auth-check", help="Verify BRAIN authentication")
    simulate = brain_sub.add_parser("simulate", help="Simulate one alpha expression")
    simulate.add_argument("--expression", required=True)
    # A manual simulation is a deliberate choice of expression, so family crowding
    # is off by default here. The 0.92 overlap check still applies.
    simulate.add_argument("--family-limit", type=int, default=99)
    simulate.add_argument(
        "--setting",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Override a simulation setting, e.g. --setting decay=20. Repeatable.",
    )

    idea = subparsers.add_parser("idea", help="Generate candidate ideas")
    idea.add_argument("--count", type=int, default=3)
    idea.add_argument("--family-limit", type=int, default=2)

    loop = subparsers.add_parser("loop", help="Run the iterative research loop")
    loop.add_argument(
        "--max-iterations",
        type=int,
        default=4,
        help="Simulations spent on refinement. 0 = unlimited: run until 8/8 or refinement stalls.",
    )
    loop.add_argument("--candidate-count", type=int, default=3)
    loop.add_argument("--family-limit", type=int, default=2)
    loop.add_argument(
        "--max-refine-failures",
        type=int,
        default=5,
        help="Consecutive rejected/failed refinements before giving up.",
    )
    loop.add_argument(
        "--seed-expression",
        default=None,
        help="Refine this alpha instead of generating a new one. Skips idea generation.",
    )
    loop.add_argument(
        "--no-record",
        action="store_true",
        help="Compatibility option; qualified candidates are always kept in the Unsubmitted queue.",
    )

    ready = subparsers.add_parser("unsubmitted", help="List locally qualified Unsubmitted alphas")

    submit = subparsers.add_parser("submit-ready", help="Submit an 8-pass alpha after explicit confirmation")
    submit.add_argument("--alpha-id", required=True)
    submit.add_argument("--confirm", required=True)

    reconcile = subparsers.add_parser(
        "reconcile-submission",
        help="Resolve an uncertain submission after checking its status in BRAIN",
    )
    reconcile.add_argument("--alpha-id", required=True)
    outcome = reconcile.add_mutually_exclusive_group(required=True)
    outcome.add_argument("--confirmed-success", action="store_true")
    outcome.add_argument("--confirmed-not-submitted", action="store_true")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "providers" and args.providers_command == "test":
        return cmd_provider_test()
    if args.command == "brain" and args.brain_command == "auth-check":
        return cmd_brain_auth_check()
    if args.command == "brain" and args.brain_command == "simulate":
        return cmd_brain_simulate(args.expression, args.family_limit, args.setting)
    if args.command == "idea":
        return cmd_idea(args.count, args.family_limit)
    if args.command == "loop":
        return cmd_loop(
            args.max_iterations,
            args.candidate_count,
            args.family_limit,
            args.max_refine_failures,
            args.seed_expression,
            args.no_record,
        )
    if args.command == "unsubmitted":
        settings = Settings.load()
        queue = ExperimentStore(settings.log_dir).read_ready_candidates()
        print(json.dumps(queue, indent=2))
        return 0
    if args.command == "submit-ready":
        return cmd_submit_ready(args.alpha_id, args.confirm)
    if args.command == "reconcile-submission":
        return cmd_reconcile_submission(args.alpha_id, args.confirmed_success)
    parser.error("Unknown command.")
    return 1
