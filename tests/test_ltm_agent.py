# Author: Rajib Dash

import json
import tempfile
import unittest
from pathlib import Path

from ltm_agent.agent import MobilityAgent
from ltm_agent.config import AgentConfig, load_config
from ltm_agent.data import (
    MobilityExample,
    MobilityFeatures,
    synthetic_examples,
    train_test_split,
)
from ltm_agent.evaluation import evaluate
from ltm_agent.model import LogisticRegression


class LtmAgentTests(unittest.TestCase):
    def test_synthetic_data_is_deterministic(self) -> None:
        self.assertEqual(synthetic_examples(20, seed=4), synthetic_examples(20, seed=4))
        with self.assertRaises(ValueError):
            MobilityFeatures(neighbor_margin_db=1, target_load=float("nan")).as_tuple()

    def test_split_is_reproducible_and_keeps_both_sets_nonempty(self) -> None:
        examples = synthetic_examples(10)
        first = train_test_split(examples, train_fraction=0.8, seed=3)
        second = train_test_split(examples, train_fraction=0.8, seed=3)
        self.assertEqual(first, second)
        self.assertEqual((len(first[0]), len(first[1])), (8, 2))

    def test_model_trains_and_evaluates_on_held_out_synthetic_data(self) -> None:
        examples = synthetic_examples(160, seed=7)
        training, test = train_test_split(examples, train_fraction=0.8, seed=7)
        model = LogisticRegression().fit(training, epochs=800, learning_rate=0.1)
        metrics = evaluate(model, test)
        self.assertEqual(metrics.sample_count, len(test))
        self.assertGreaterEqual(metrics.accuracy, 0.9)

    def test_recommendation_obeys_configured_threshold(self) -> None:
        class FixedModel:
            def predict_probability(self, features: MobilityFeatures) -> float:
                return 0.6

        features = MobilityFeatures(neighbor_margin_db=2, target_load=0.5)
        low_threshold = MobilityAgent(FixedModel(), AgentConfig(decision_threshold=0.6))
        high_threshold = MobilityAgent(FixedModel(), AgentConfig(decision_threshold=0.7))
        self.assertTrue(low_threshold.recommend(features).candidate_recommended)
        self.assertFalse(high_threshold.recommend(features).candidate_recommended)

    def test_config_loads_json_and_rejects_invalid_values(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({"seed": 11, "samples": 20}), encoding="utf-8")
            self.assertEqual(load_config(path).seed, 11)
            self.assertEqual(load_config(path).samples, 20)

        with self.assertRaises(ValueError):
            AgentConfig(train_fraction=1.0)


class FixedModel:
    def __init__(self, probability: float) -> None:
        self.probability = probability

    def predict_probability(self, features: MobilityFeatures) -> float:
        return self.probability


def example(label: int, margin: float = 1.0, load: float = 0.5) -> MobilityExample:
    return MobilityExample(MobilityFeatures(margin, load), label)


class DataTests(unittest.TestCase):
    def test_labels_follow_the_documented_rule(self) -> None:
        examples = synthetic_examples(500, seed=3)
        self.assertEqual({e.switch_candidate for e in examples}, {0, 1})
        for item in examples:
            margin, load = item.features.as_tuple()
            with self.subTest(margin=margin, load=load):
                self.assertEqual(item.switch_candidate, int(margin > 2 + 5 * load))

    def test_split_keeps_every_example_once(self) -> None:
        examples = synthetic_examples(25)
        training, test = train_test_split(examples, 0.6, seed=1)
        key = repr
        self.assertEqual(sorted(training + test, key=key), sorted(examples, key=key))

    def test_split_never_returns_an_empty_side(self) -> None:
        for fraction in (0.01, 0.99):
            with self.subTest(fraction=fraction):
                training, test = train_test_split(synthetic_examples(3), fraction, 1)
                self.assertTrue(training and test)

    def test_invalid_arguments_are_rejected(self) -> None:
        for label in (-1, 2):
            with self.subTest(label=label), self.assertRaises(ValueError):
                example(label)
        with self.assertRaises(ValueError):
            synthetic_examples(0)
        with self.assertRaises(ValueError):
            train_test_split(synthetic_examples(1), 0.5, 1)
        for fraction in (0, 1):
            with self.subTest(fraction=fraction), self.assertRaises(ValueError):
                train_test_split(synthetic_examples(4), fraction, 1)


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.model = LogisticRegression().fit(synthetic_examples(160), epochs=200)

    def probability(self, margin: float, load: float) -> float:
        return self.model.predict_probability(MobilityFeatures(margin, load))

    def test_stronger_neighbour_raises_and_higher_load_lowers_the_score(self) -> None:
        by_margin = [self.probability(margin, 0.5) for margin in (-4, 0, 4, 8)]
        by_load = [self.probability(4, load) for load in (1.0, 0.6, 0.3, 0.0)]
        for scores in (by_margin, by_load):
            self.assertEqual(scores, sorted(set(scores)))

    def test_extreme_margins_stay_within_probability_bounds(self) -> None:
        for margin in (-1e6, 1e6):
            with self.subTest(margin=margin):
                self.assertTrue(0 < self.probability(margin, 0.5) < 1)

    def test_version_changes_only_with_the_parameters(self) -> None:
        same = LogisticRegression().fit(synthetic_examples(160), epochs=200)
        other = LogisticRegression().fit(synthetic_examples(160), epochs=201)
        self.assertEqual(self.model.version, same.version)
        self.assertNotEqual(self.model.version, other.version)

    def test_invalid_training_input_is_rejected(self) -> None:
        both = [example(0), example(1)]
        for examples, options in (
            ([], {}),
            ([example(1), example(1)], {}),
            (both, {"epochs": 0}),
            (both, {"learning_rate": 0}),
            (both, {"learning_rate": float("nan")}),
        ):
            with self.subTest(examples=examples, options=options):
                with self.assertRaises(ValueError):
                    LogisticRegression().fit(examples, **options)


class EvaluationTests(unittest.TestCase):
    def test_accuracy_counts_correct_predictions(self) -> None:
        examples = [example(1), example(1), example(1), example(0)]
        self.assertEqual(evaluate(FixedModel(0.9), examples).accuracy, 0.75)

    def test_probability_equal_to_the_threshold_counts_as_positive(self) -> None:
        self.assertEqual(evaluate(FixedModel(0.5), [example(1)], 0.5).accuracy, 1.0)

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            evaluate(FixedModel(0.5), [])
        with self.assertRaises(ValueError):
            evaluate(FixedModel(0.5), [example(1)], threshold=1.1)


class ConfigTests(unittest.TestCase):
    def test_limits_are_inclusive_where_documented(self) -> None:
        self.assertEqual(AgentConfig(samples=4).samples, 4)
        for threshold in (0, 1):
            self.assertEqual(
                AgentConfig(decision_threshold=threshold).decision_threshold, threshold
            )

    def test_each_invalid_value_is_rejected(self) -> None:
        for name, value in (
            ("samples", 3),
            ("train_fraction", 0),
            ("epochs", 0),
            ("learning_rate", 0),
            ("learning_rate", float("inf")),
            ("decision_threshold", -0.1),
            ("decision_threshold", 1.1),
        ):
            with self.subTest(name=name, value=value):
                with self.assertRaisesRegex(ValueError, name):
                    AgentConfig(**{name: value})


if __name__ == "__main__":
    unittest.main()
