import unittest

import numpy as np
import pandas as pd

from compare_windows import audit, bounds, optimize, WINDOWS


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.data = pd.DataFrame({"ID": [1, 2], "Last": ["2025-01-01"] * 2,
                                  "interval_days": [100, 100], "EstMH_hours": [12., 12.]})

    def test_inclusive_endpoints_and_rounding(self):
        for window, expected in zip(WINDOWS, [([80, 9, 4], [90, 9, 4]), ([90, 10, 5], [100, 11, 5])]):
            left, right = bounds([100, 11, 5], *window)
            self.assertEqual((left.tolist(), right.tolist()), expected)
            self.assertTrue(np.all(left <= right))
        self.assertEqual(bounds([2191], 90, 100)[1].item(), 2191)

    def test_impossible_and_invalid_intervals(self):
        for x in (0, 1, np.nan, -1, 5.1, np.inf):
            with self.subTest(x=x), self.assertRaises(ValueError):
                bounds([x], 80, 90)
        with self.assertRaises(ValueError):
            bounds([10], 100, 90)

    def test_capacity_and_reproducibility(self):
        for window in WINDOWS:
            a = optimize(self.data, window, seed=23, population=8, generations=4)
            b = optimize(self.data, window, seed=23, population=8, generations=4)
            pd.testing.assert_frame_equal(a, b)
            self.assertEqual(a["Planned"].nunique(), 2)
            self.assertEqual(audit(self.data, a.iloc[::-1], window)["peak_hours"], 12)

    def test_no_feasible_solution_is_reported(self):
        data = self.data.assign(interval_days=5)
        with self.assertRaisesRegex(ValueError, "No feasible"):
            optimize(data, (90, 100), population=4, generations=1)

    def test_audit_rejects_fabricated_or_missing_placements(self):
        plan = self.data.assign(Planned=["2025-04-01"] * 2)
        with self.assertRaisesRegex(ValueError, "capacity"):
            audit(self.data, plan, (90, 100))
        with self.assertRaisesRegex(ValueError, "outside"):
            audit(self.data, plan.assign(Planned="2025-03-01"), (90, 100))
        with self.assertRaisesRegex(ValueError, "IDs"):
            audit(self.data, plan.iloc[:1], (90, 100))
        with self.assertRaisesRegex(ValueError, "positive"):
            optimize(self.data.assign(EstMH_hours=np.nan), (80, 90))

    def test_work_exactly_at_limit_is_allowed(self):
        data = self.data.assign(EstMH_hours=10)
        plan = data.assign(Planned=["2025-04-01"] * 2)
        for window in WINDOWS:
            self.assertEqual(audit(data, plan, window)["peak_hours"], 20)
