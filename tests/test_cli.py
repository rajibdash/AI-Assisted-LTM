# Author: Rajib Dash

"""Tests for the `ltm-agent` command line: output, exit codes, and errors."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ltm_agent.cli import main

ROOT = Path(__file__).resolve().parents[1]
CONFIG = str(ROOT / "config/default.json")
CANDIDATES = str(ROOT / "config/example_candidates.json")


def run(*arguments: str) -> tuple[int, str, str]:
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = main(list(arguments))
    return status, output.getvalue(), errors.getvalue()


class DemoCommandTests(unittest.TestCase):
    def test_demo_reports_metrics_and_one_recommendation(self) -> None:
        status, output, errors = run("demo", "--config", CONFIG)
        self.assertEqual((status, errors), (0, ""))
        result = json.loads(output)
        self.assertEqual(
            set(result), {"scope", "evaluation", "example_recommendation", "note"}
        )
        # 160 samples with an 80% training split leave 32 for evaluation.
        self.assertEqual(result["evaluation"]["sample_count"], 32)
        self.assertGreaterEqual(result["evaluation"]["accuracy"], 0.9)
        self.assertIs(result["example_recommendation"]["candidate_recommended"], True)
        self.assertGreater(result["example_recommendation"]["probability"], 0.5)

    def test_demo_is_reproducible(self) -> None:
        self.assertEqual(run("demo", "--config", CONFIG), run("demo", "--config", CONFIG))


class ErrorHandlingTests(unittest.TestCase):
    def assert_rejected(self, *arguments: str) -> None:
        status, output, errors = run(*arguments)
        self.assertEqual((status, output), (2, ""))
        self.assertTrue(errors.startswith("error: "), errors)

    def test_missing_files_return_exit_code_2(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / "missing.json")
            self.assert_rejected("demo", "--config", missing)
            self.assert_rejected(
                "decide", "--config", CONFIG, "--candidates", missing
            )

    def test_bad_configuration_returns_exit_code_2(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            for content in (
                "{not json",
                "[]",
                '{"unknown": 1}',
                '{"samples": 1}',
                '{"samples": "many"}',
                '{"policy": {"max_k": 0}}',
            ):
                path.write_text(content, encoding="utf-8")
                with self.subTest(content=content):
                    self.assert_rejected("demo", "--config", str(path))

    def test_bad_candidates_return_exit_code_2(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidates.json"
            path.write_text('{"schemaVersion": "9.9"}', encoding="utf-8")
            self.assert_rejected(
                "decide", "--config", CONFIG, "--candidates", str(path)
            )

    def test_missing_command_is_a_usage_error(self) -> None:
        with self.assertRaises(SystemExit) as raised:
            run()
        self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
