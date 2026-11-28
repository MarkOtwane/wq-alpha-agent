from __future__ import annotations

import json
import os
import tempfile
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


    def _write_json_atomic(self, path: Path, payload: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=path.name, dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    @property
    def ready_path(self) -> Path:
        return self.root / "unsubmitted_alphas.json"

    @property
    def ledger_path(self) -> Path:
        return self.root / "submission_ledger.json"

    def read_ready_candidates(self) -> dict:
        if not self.ready_path.exists():
            return {}
        return json.loads(self.ready_path.read_text(encoding="utf-8"))

    def write_ready_candidate(self, record: IterationRecord) -> None:
        """Persist an 8/8 candidate without treating it as submitted."""
        candidates = self.read_ready_candidates()
        alpha_id = record.evaluation.alpha_id
        candidates[alpha_id] = {
            "alpha_id": alpha_id,
            "status": "UNSUBMITTED",
            "expression": record.idea.expression,
            "family": record.idea.family,
            "rationale": record.idea.rationale,
            "settings": record.idea.settings,
            "evaluation": record.evaluation.to_dict(),
        }
        self._write_json_atomic(self.ready_path, candidates)

    def read_ledger(self) -> dict:
        if not self.ledger_path.exists():
            return {"submissions": [], "in_flight": None}
        return json.loads(self.ledger_path.read_text(encoding="utf-8"))

    def write_ledger(self, ledger: dict) -> None:
        self._write_json_atomic(self.ledger_path, ledger)
