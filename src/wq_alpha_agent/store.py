from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .models import Evaluation, IterationRecord


class ExperimentStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def write_iteration(self, record: IterationRecord) -> Path:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.root / f"iteration-{record.iteration:02d}-{timestamp}.json"
        path.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")
        return path

    def write_summary(self, evaluation: Evaluation) -> Path:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.root / f"summary-{timestamp}.md"
        lines = [
            f"# Alpha {evaluation.alpha_id}",
            "",
            f"- All passed: `{evaluation.all_passed}`",
            f"- Summary: {evaluation.summary}",
            f"- Next action: {evaluation.next_action}",
            "",
            "## Gates",
        ]
        for gate in evaluation.gates:
            lines.append(f"- `{gate.name}`: `{gate.passed}` value=`{gate.value}` requirement=`{gate.requirement}`")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
