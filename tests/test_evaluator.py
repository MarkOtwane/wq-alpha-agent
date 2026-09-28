import unittest

from wq_alpha_agent.evaluator import GateEvaluator


class EvaluatorTests(unittest.TestCase):
    def test_marks_all_gates_passed(self) -> None:
        result = {
            "alpha_id": "abc123",
            "metrics": {
                "turnover": 0.21,
                "sharpe": 1.31,
                "fitness": 1.02,
                "sub_universe_sharpe": 0.05,
            },
            "checks": {
                "weight_distribution": True,
                "competition_eligibility": True,
                "self_correlation": 0.42,
            },
        }
        evaluation = GateEvaluator().evaluate(result)
        self.assertTrue(evaluation.all_passed)

    def test_recommends_settings_sweep_when_sharpe_passes(self) -> None:
        result = {
            "metrics": {
                "turnover": 0.81,
                "sharpe": 1.45,
                "fitness": 0.88,
                "sub_universe_sharpe": 0.04,
            },
            "checks": {
                "weight_distribution": True,
                "competition_eligibility": True,
                "self_correlation": 0.30,
            },
        }
        evaluation = GateEvaluator().evaluate(result)
        self.assertIn("sweep decay", evaluation.next_action.lower())

if __name__ == "__main__":
    unittest.main()
