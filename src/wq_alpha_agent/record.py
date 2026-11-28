"""Append confirmed successful submissions to submitted-alphas.md.

Append-only by design. The guard reads every backticked expression in that file
as a correlation hazard, so recording a winner immediately stops the agent from
rediscovering it on the next run. Existing rows are never rewritten — this file
is the team's shared record and CLAUDE.md forbids overwriting it.
"""

from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from .models import Evaluation

ROW_PATTERN = re.compile(r"^\|\s*(\d+)\s*\|")


def next_index(markdown: str) -> int:
    indices = [int(match.group(1)) for line in markdown.splitlines() if (match := ROW_PATTERN.match(line))]
    return max(indices, default=0) + 1


def is_already_recorded(markdown: str, expression: str) -> bool:
    compact = re.sub(r"\s+", "", expression)
    return any(re.sub(r"\s+", "", found) == compact for found in re.findall(r"`([^`]+)`", markdown))


def build_note(evaluation: Evaluation, settings: dict) -> str:
    metrics = evaluation.raw_result.get("metrics", {})
    checks = evaluation.raw_result.get("checks", {})
    parts = [
        f"Universe {settings.get('universe')}",
        f"Delay {settings.get('delay')}",
        f"Neutralization {settings.get('neutralization')}",
        f"Decay {settings.get('decay')}",
    ]
    stats = [
        f"Sharpe {metrics.get('sharpe')}",
        f"Fitness {metrics.get('fitness')}",
        f"Turnover {metrics.get('turnover')}",
        f"SelfCorr {checks.get('self_correlation')}",
    ]
    # No pipes: this string sits inside a markdown table cell, and a stray "|"
    # would split the row into extra columns.
    return (
        f"{', '.join(parts)} — 8 PASS ⭐ — {', '.join(stats)} — "
        f"alpha {evaluation.alpha_id}, recorded {datetime.now(ZoneInfo("Africa/Nairobi")).date().isoformat()}"
    )


def append_submitted_alpha(path: Path, expression: str, evaluation: Evaluation, settings: dict) -> tuple[bool, str]:
    """Returns (written, message). Never raises on a missing file — recording is
    a convenience, and losing it must not sink a successful run."""
    if not path.exists():
        return False, f"{path.name} not found; alpha not recorded."

    markdown = path.read_text(encoding="utf-8")
    if is_already_recorded(markdown, expression):
        return False, f"Already present in {path.name}; nothing appended."

    index = next_index(markdown)
    row = f"| {index} | `{expression}` | {build_note(evaluation, settings)} |"
    body = markdown.rstrip("\n") + "\n" + row + "\n"
    path.write_text(body, encoding="utf-8")
    return True, f"Recorded as row {index} in {path.name}."
