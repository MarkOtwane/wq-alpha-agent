import unittest

from wq_alpha_agent.context import extract_verified_operators
from wq_alpha_agent.guard import AlphaGuard, infer_family


OPERATORS = """
`rank(x)`
`signed_power(x, y)`
`ts_mean(x, d)`
`ts_regression(y, x, d, lag=0, rettype=0)`
`group_mean(x, weight, group)`
`winsorize(x, std=4)`
"""

SUBMITTED = """
| 1 | `signed_power(rank((open-close)/close)*rank(volume/ts_mean(volume,120)),0.3)` | |
| 2 | `winsorize(-ts_regression(returns, group_mean(returns, 1, sector), 10, lag=0, rettype=0), std=4)` | |
"""


class GuardTests(unittest.TestCase):
    def test_infers_range_location_family(self) -> None:
        self.assertEqual(infer_family("signed_power(rank((open-close)/close),0.3)"), "range_location")

    def test_rejects_overlapping_expression(self) -> None:
        guard = AlphaGuard(SUBMITTED, extract_verified_operators(OPERATORS))
        result = guard.novelty_check("signed_power(rank((open-close)/close)*rank(volume/ts_mean(volume,120)),0.3)")
        self.assertFalse(result.allowed)

    def test_accepts_new_family(self) -> None:
        guard = AlphaGuard(SUBMITTED, extract_verified_operators(OPERATORS))
        result = guard.novelty_check("winsorize(rank(cashflow/equity), std=4)", family_limit=3)
        self.assertTrue(result.allowed)

if __name__ == "__main__":
    unittest.main()
