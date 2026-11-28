import tempfile
import unittest
from pathlib import Path

from wq_alpha_agent.cli import _official_check_failures
from wq_alpha_agent.models import AlphaIdea, Evaluation, GateResult, IterationRecord
from wq_alpha_agent.store import ExperimentStore


CHECK_NAMES = [
    "LOW_SHARPE", "LOW_FITNESS", "LOW_TURNOVER", "HIGH_TURNOVER",
    "CONCENTRATED_WEIGHT", "LOW_SUB_UNIVERSE_SHARPE",
    "SELF_CORRELATION", "MATCHES_COMPETITION",
]


class SubmissionSafetyTests(unittest.TestCase):
    def test_all_official_checks_must_be_pass(self):
        payload = {"is": {"checks": [{"name": name, "result": "PASS"} for name in CHECK_NAMES]}}
        self.assertEqual(_official_check_failures(payload), [])

    def test_pending_or_missing_official_check_blocks(self):
        checks = [{"name": name, "result": "PASS"} for name in CHECK_NAMES]
        checks[0]["result"] = "PENDING"
        failures = _official_check_failures({"is": {"checks": checks}})
        self.assertIn("LOW_SHARPE=PENDING", failures)
        self.assertNotIn("LOW_SHARPE", failures)

    def test_ready_candidate_is_not_marked_submitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ExperimentStore(Path(tmp))
            evaluation = Evaluation(
                alpha_id="alpha-1", all_passed=True,
                gates=[GateResult(str(i), True, 1, "pass") for i in range(8)],
                raw_result={}, summary="8/8", next_action="ready",
            )
            idea = AlphaIdea("rank(close)", "other", "test")
            store.write_ready_candidate(IterationRecord(1, idea, evaluation))
            saved = store.read_ready_candidates()["alpha-1"]
            self.assertEqual(saved["status"], "UNSUBMITTED")
            self.assertTrue(saved["evaluation"]["all_passed"])
            self.assertFalse(store.ledger_path.exists())


if __name__ == "__main__":
    unittest.main()
