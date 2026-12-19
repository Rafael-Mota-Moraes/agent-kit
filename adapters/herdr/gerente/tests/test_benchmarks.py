"""Histórico simulado, sem leitura de entregas ou sessões reais."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from benchmarks import report


def delivery(strategy, seconds, cohort="busca", outcome="delivered", **fields):
    return dict(strategy=strategy, seconds=seconds, cohort=cohort, outcome=outcome, **fields)


class BenchmarkTests(unittest.TestCase):
    def test_empty_and_legacy_records(self):
        self.assertEqual(report([])["cohorts"], {})
        legacy = {"outcome": "delivered", "seconds": 10, "jobs": 0, "by_agent": []}
        records = [legacy.copy(), delivery("solo", 20, cohort=None), delivery(None, 30)]
        result = report(records)
        self.assertEqual(result["cohorts"], {})
        self.assertEqual(result["excluded"], 3)
        self.assertEqual(records[0], legacy)

    def test_wall_time_and_missing_measurements(self):
        records = [
            delivery("mixed", 80, integration_seconds=20, validation_seconds=10, fixes=0),
            delivery("mixed", 60, integration_seconds=0, validation_seconds=None, fixes=3),
            delivery("mixed", 400, fixes=None, codex_tokens=900, opencode_tokens=50),
        ]
        stats = report(records)["cohorts"]["busca"]["mixed"]
        self.assertEqual(stats["delivered"], 3)
        self.assertEqual(stats["seconds"], {"samples": 3, "median": 80, "total": 540})
        self.assertEqual(stats["integration_seconds"]["median"], 10)
        self.assertEqual(stats["validation_seconds"]["samples"], 1)
        self.assertEqual(stats["fixes"], {"samples": 2, "median": 1.5, "total": 3})
        self.assertEqual(
            stats["estimated_saved_seconds"], {"samples": 0, "median": None, "total": None}
        )
        self.assertIsNone(stats["vs_solo"])

    def test_estimates_use_paired_differences(self):
        records = [
            delivery("codex", 50, solo_seconds=40),
            delivery("codex", 30, solo_seconds=100),
            delivery("codex", 20, solo_seconds=20),
            delivery("codex", 900, solo_seconds=None),
            delivery("codex", None, solo_seconds=15),
        ]
        stats = report(records)["cohorts"]["busca"]["codex"]
        self.assertEqual(
            stats["estimated_saved_seconds"], {"samples": 3, "median": 0, "total": 60}
        )
        self.assertIsNone(stats["vs_solo"])

    def test_threshold_applies_to_both_strategies_in_each_cohort(self):
        records = (
            [delivery("solo", 100)] * 4
            + [delivery("solo", 100, cohort="interface")] * 5
            + [delivery("solo", 1, outcome="partial"), delivery("solo", 2, outcome="cancelled")]
            + [delivery("opencode", 80, solo_seconds=500)] * 5
            + [delivery("mixed", 10)] * 4
            + [delivery("mixed", None)]
        )
        result = report(records)
        self.assertEqual(result["minimum_deliveries"], 5)
        self.assertEqual(result["excluded"], 2)
        self.assertIsNone(result["cohorts"]["busca"]["opencode"]["vs_solo"])
        records.append(delivery("solo", 1000))
        stats = report(records)["cohorts"]["busca"]
        self.assertIsNone(stats["solo"]["vs_solo"])
        self.assertIsNone(stats["mixed"]["vs_solo"])
        self.assertEqual(stats["opencode"]["vs_solo"], {"saved_seconds": 20, "saved_percent": 20})

    def test_slower_strategy_and_zero_baseline(self):
        records = [delivery("solo", 0)] * 5 + [delivery("codex", 3)] * 5
        comparison = report(records)["cohorts"]["busca"]["codex"]["vs_solo"]
        self.assertEqual(comparison, {"saved_seconds": -3, "saved_percent": None})
