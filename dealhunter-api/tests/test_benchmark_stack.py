import unittest

from scripts.benchmark_stack import _measure, _percentile


class BenchmarkStackTests(unittest.TestCase):
    def test_percentiles_use_nearest_rank_for_small_samples(self):
        samples = [4.0, 1.0, 3.0, 2.0]

        self.assertEqual(_percentile(samples, 0.50), 2.0)
        self.assertEqual(_percentile(samples, 0.95), 4.0)
        self.assertEqual(_percentile([], 0.99), 0.0)

    def test_measure_reports_failures_and_latency_percentiles(self):
        def operation(index):
            if index == 1:
                raise RuntimeError("expected test failure")

        result = _measure(
            name="test",
            operation_count=4,
            concurrency=2,
            operation=operation,
        )

        self.assertEqual(result.operations, 4)
        self.assertEqual(result.failures, 1)
        self.assertGreaterEqual(result.duration_seconds, 0)
        self.assertGreaterEqual(result.latency_ms["p99"], result.latency_ms["p50"])


if __name__ == "__main__":
    unittest.main()
