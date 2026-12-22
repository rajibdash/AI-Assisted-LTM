# Author: Rajib Dash

"""Check that the Python and C++ implementations agree on the same inputs."""

import math
import random
import unittest

from ltm_agent import mobility_context as mc
from ltm_agent.data import MobilityFeatures

try:
    import ltm_native
except ImportError:
    ltm_native = None


def random_windows(count: int) -> list[mc.TrajectoryWindow]:
    generator = random.Random(11)
    return [
        mc.TrajectoryWindow(
            mc.MobilityObservation(
                f"cell-{index}",
                generator.uniform(-20, 20),
                generator.uniform(0, 1),
                index,
            )
            for index in range(generator.randint(1, 6))
        )
        for _ in range(count)
    ]


@unittest.skipIf(
    ltm_native is None,
    "ltm_native extension is not built; run 'python -m pip install -e .'",
)
class PythonNativeParityTests(unittest.TestCase):
    def test_window_aggregates_agree(self) -> None:
        for window in random_windows(50):
            native = window._to_native()
            with self.subTest(window=window.observations):
                self.assertEqual(len(window), len(native))
                self.assertAlmostEqual(window.margin_trend(), native.margin_trend())
                self.assertAlmostEqual(
                    window.average_target_load(), native.average_target_load()
                )

    def test_window_recommendation_matches_the_documented_formula(self) -> None:
        recommender = mc.LtmRecommender()
        for window in random_windows(50):
            latest = window.observations[-1]
            logit = -2.0 + 0.35 * latest.neighbor_margin_db - 5.0 * latest.target_load
            trend = max(-0.1, min(0.1, 0.01 * window.margin_trend()))
            urgency = max(0.0, min(1.0, 1 / (1 + math.exp(-logit)) + trend))
            with self.subTest(window=window.observations):
                result = recommender.recommend_window(window)
                self.assertEqual(result.cell_id, latest.cell_id)
                self.assertAlmostEqual(result.urgency, urgency)
                self.assertAlmostEqual(result.confidence, abs(2 * urgency - 1))
                self.assertEqual(result.recommended, urgency >= 0.5)

    def test_feature_validation_agrees(self) -> None:
        nan, inf = float("nan"), float("inf")
        for margin in (-inf, -1e6, 0.0, 1e6, inf, nan):
            for load in (-inf, -1e-9, 0.0, 0.5, 1.0, 1 + 1e-9, inf, nan):
                with self.subTest(margin=margin, load=load):
                    self.assertEqual(
                        self.accepts(lambda: MobilityFeatures(margin, load).as_tuple()),
                        self.accepts(lambda: ltm_native.validate_features(margin, load)),
                    )

    def test_sequence_order_validation_agrees(self) -> None:
        for indexes in ((0, 0), (0, 1), (1, 0)):
            python, native = mc.TrajectoryWindow(), ltm_native.TrajectoryWindow()
            first, last = indexes
            python.add_observation(mc.MobilityObservation("A", 1.0, 0.5, first))
            native.add_observation(ltm_native.MobilityObservation("A", 1.0, 0.5, first))
            with self.subTest(indexes=indexes):
                self.assertEqual(
                    self.accepts(
                        lambda: python.add_observation(
                            mc.MobilityObservation("B", 1.0, 0.5, last)
                        )
                    ),
                    self.accepts(
                        lambda: native.add_observation(
                            ltm_native.MobilityObservation("B", 1.0, 0.5, last)
                        )
                    ),
                )

    @staticmethod
    def accepts(action) -> bool:
        try:
            action()
        except ValueError:
            return False
        return True


if __name__ == "__main__":
    unittest.main()
