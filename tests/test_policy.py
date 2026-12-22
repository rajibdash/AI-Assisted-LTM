# Author: Rajib Dash

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ltm_agent.cli import main
from ltm_agent.config import PolicyConfig, load_config
from ltm_agent.data import MobilityFeatures
from ltm_agent.policy import (
    CandidateCell,
    CandidatePolicy,
    CandidateRequest,
    DecisionMode,
    ReasonCode,
    load_request,
)

ROOT = Path(__file__).resolve().parents[1]


class MarginModel:
    """Return margin / 10 as the probability, so tests can choose scores."""

    def predict_probability(self, features: MobilityFeatures) -> float:
        return features.neighbor_margin_db / 10


class BrokenModel:
    def predict_probability(self, features: MobilityFeatures) -> float:
        raise RuntimeError("scoring failed")


class NanModel:
    def predict_probability(self, features: MobilityFeatures) -> float:
        return float("nan")


def cell(name: str, margin: float, load: float = 0.2, age: float = 0) -> CandidateCell:
    return CandidateCell(name, MobilityFeatures(margin, load), age)


def decide(*cells: CandidateCell, model=MarginModel(), **options):
    config = options.pop("config", PolicyConfig())
    policy = CandidatePolicy(model, config, clock=lambda: 0.0, **options)
    return policy.decide(CandidateRequest("txn", cells))


class CandidatePolicyTests(unittest.TestCase):
    def test_high_confidence_selects_only_the_best_cell(self) -> None:
        result = decide(cell("B", 9.1), cell("C", 9.5))
        self.assertIs(result.mode, DecisionMode.TOP1)
        self.assertIs(result.reason, ReasonCode.AI_TOP1_HIGH_CONF)
        self.assertEqual(result.selected_cells, ("C",))
        self.assertEqual([c.cell_id for c in result.ranked_candidates], ["C", "B"])

    def test_medium_confidence_is_bounded_by_max_k(self) -> None:
        cells = (cell("B", 7.5), cell("C", 8.0), cell("D", 7.8))
        result = decide(*cells)
        self.assertIs(result.mode, DecisionMode.TOPK)
        self.assertEqual(result.selected_cells, ("C", "D"))
        wider = decide(*cells, config=PolicyConfig(max_k=5))
        self.assertEqual(wider.selected_cells, ("C", "D", "B"))

    def test_top_k_excludes_low_confidence_cells(self) -> None:
        self.assertEqual(decide(cell("B", 8), cell("C", 6)).selected_cells, ("B",))

    def test_low_confidence_uses_baseline(self) -> None:
        result = decide(cell("B", 5.0), cell("C", 6.0))
        self.assertIs(result.mode, DecisionMode.BASELINE)
        self.assertIs(result.reason, ReasonCode.FALLBACK_LOW_CONF)
        self.assertEqual(result.selected_cells, ("C",))

    def test_confident_rejection_is_not_treated_as_a_recommendation(self) -> None:
        result = decide(cell("B", 0.1), decision_threshold=0.0)
        self.assertIs(result.mode, DecisionMode.BASELINE)
        self.assertEqual(result.selected_cells, ())

    def test_stale_cells_are_excluded(self) -> None:
        result = decide(cell("B", 9.9, age=201), cell("C", 9.2, age=200))
        self.assertEqual(result.selected_cells, ("C",))
        stale = decide(cell("B", 9.9, age=201))
        self.assertIs(stale.reason, ReasonCode.FALLBACK_STALE_FEATURES)
        self.assertEqual(stale.selected_cells, ())

    def test_overloaded_cells_are_never_selected(self) -> None:
        result = decide(cell("B", 9.9, load=0.95))
        self.assertIs(result.reason, ReasonCode.FALLBACK_NO_ADMISSIBLE_TARGET)
        self.assertEqual(result.selected_cells, ())

    def test_model_failures_use_baseline(self) -> None:
        for model in (None, BrokenModel(), NanModel()):
            with self.subTest(model=model):
                result = decide(cell("B", 4), cell("C", 9), model=model)
                self.assertIs(result.reason, ReasonCode.FALLBACK_AI_UNAVAILABLE)
                self.assertEqual(result.selected_cells, ("C",))
                self.assertEqual(result.ranked_candidates, ())

    def test_late_inference_is_discarded(self) -> None:
        ticks = iter((0.0, 0.021))
        policy = CandidatePolicy(
            MarginModel(), PolicyConfig(), clock=lambda: next(ticks)
        )
        result = policy.decide(CandidateRequest("txn", (cell("B", 9.9),)))
        self.assertIs(result.reason, ReasonCode.FALLBACK_TIMEOUT)
        self.assertEqual(result.ranked_candidates, ())
        self.assertEqual(result.selected_cells, ("B",))

    def test_values_exactly_on_a_limit_are_accepted(self) -> None:
        # Binary fractions, so that every comparison is exact.
        config = PolicyConfig(
            high_confidence=0.75,
            low_confidence=0.5,
            max_target_load=0.5,
            baseline_margin_db=4.0,
        )

        class Fixed:
            def __init__(self, score: float) -> None:
                self.score = score

            def predict_probability(self, features: MobilityFeatures) -> float:
                return self.score

        at_cap = cell("B", 4.0, load=0.5)
        high = decide(at_cap, model=Fixed(0.875), config=config)
        self.assertIs(high.mode, DecisionMode.TOP1)
        low = decide(at_cap, model=Fixed(0.75), config=config)
        self.assertIs(low.mode, DecisionMode.TOPK)
        threshold = decide(
            at_cap, model=Fixed(0.75), config=config, decision_threshold=0.75
        )
        self.assertIs(threshold.mode, DecisionMode.TOPK)
        baseline = decide(at_cap, model=None, config=config)
        self.assertEqual(baseline.selected_cells, ("B",))
        below = decide(cell("B", 3.9), model=None, config=config)
        self.assertEqual(below.selected_cells, ())

    def test_inference_exactly_on_budget_is_accepted(self) -> None:
        ticks = iter((0.0, 1.0))
        policy = CandidatePolicy(
            MarginModel(),
            PolicyConfig(latency_budget_ms=1000),
            clock=lambda: next(ticks),
        )
        result = policy.decide(CandidateRequest("txn", (cell("B", 9.5),)))
        self.assertIs(result.mode, DecisionMode.TOP1)
        self.assertEqual(result.inference_ms, 1000)

    def test_ties_do_not_depend_on_input_order(self) -> None:
        for model in (MarginModel(), None):
            with self.subTest(model=model):
                first = decide(cell("B", 9.5), cell("C", 9.5), model=model)
                second = decide(cell("C", 9.5), cell("B", 9.5), model=model)
                self.assertEqual(first, second)

    def test_invalid_requests_and_config_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            CandidateRequest("txn", ())
        with self.assertRaises(ValueError):
            CandidateRequest("txn", (cell("B", 1), cell("B", 2)))
        with self.assertRaises(ValueError):
            CandidateRequest("", (cell("B", 1),))
        with self.assertRaises(ValueError):
            cell("B", 1, age=-1)
        with self.assertRaises(ValueError):
            cell("", 1)
        with self.assertRaises(ValueError):
            CandidatePolicy(None, PolicyConfig(), decision_threshold=1.1)
        for values in (
            {"version": ""},
            {"low_confidence": 0.9},
            {"baseline_margin_db": float("inf")},
            {"max_k": 0},
            {"freshness_ms": float("nan")},
            {"max_target_load": 2},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                PolicyConfig(**values)


class DecideCommandTests(unittest.TestCase):
    def test_shipped_example_produces_a_versioned_decision(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main(
                [
                    "decide",
                    "--config",
                    str(ROOT / "config/default.json"),
                    "--candidates",
                    str(ROOT / "config/example_candidates.json"),
                ]
            )
        self.assertEqual(status, 0)
        decision = json.loads(output.getvalue())
        self.assertEqual(decision["schemaVersion"], "1.0")
        self.assertEqual(decision["hoTxnId"], "example-txn-1")
        self.assertTrue(decision["modelVersion"].startswith("synthetic-lr-"))
        # cell-D is overloaded and cell-E is stale in the example.
        self.assertLessEqual(set(decision["selectedCells"]), {"cell-B", "cell-C"})

    def test_malformed_requests_and_policy_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            for content in ([], {}, {"schemaVersion": "1.0", "hoTxnId": "x"}):
                path.write_text(json.dumps(content), encoding="utf-8")
                with self.subTest(content=content), self.assertRaises(ValueError):
                    load_request(path)
            path.write_text(json.dumps({"policy": 3}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
