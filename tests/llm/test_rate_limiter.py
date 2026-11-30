import threading
import unittest
from unittest.mock import patch

from pipeline_smith.llm.rate_limiter import RateLimiter


class TestRateLimiter(unittest.TestCase):

    def test_blocks_when_over_budget(self):
        limiter = RateLimiter(limit_per_minute=100)
        limiter.wait_and_consume(100)

        blocked = threading.Event()

        def try_consume():
            limiter.wait_and_consume(10)
            blocked.set()

        thread = threading.Thread(target=try_consume, daemon=True)
        thread.start()
        thread.join(timeout=0.5)
        self.assertFalse(blocked.is_set(), "Expected rate limiter to block, but it returned immediately")

    def test_tokens_free_after_window_expires(self):
        fake_time = [0.0]

        def mock_monotonic():
            return fake_time[0]

        with patch("pipeline_smith.llm.rate_limiter.time.monotonic", side_effect=mock_monotonic), \
             patch("pipeline_smith.llm.rate_limiter.time.sleep"):
            limiter = RateLimiter(limit_per_minute=100)
            limiter.wait_and_consume(100)

            # At t=0, budget is full. Jump to t=61 — old usage should be purged.
            fake_time[0] = 61.0
            limiter.wait_and_consume(50)  # should succeed without blocking

            self.assertEqual(len(limiter._recent_usage), 1)
            self.assertEqual(limiter._recent_usage[0].amount, 50)

    def test_fill_blocks_until_oldest_usage_expires(self):
        fake_time = [0.0]
        sleeps = []

        def mock_sleep(seconds):
            sleeps.append(seconds)
            fake_time[0] += seconds

        with patch("pipeline_smith.llm.rate_limiter.time.monotonic", side_effect=lambda: fake_time[0]), \
             patch("pipeline_smith.llm.rate_limiter.time.sleep", side_effect=mock_sleep):
            limiter = RateLimiter(limit_per_minute=4, unit="requests")
            limiter.wait_and_consume(1)
            fake_time[0] = 20.0
            limiter.wait_and_consume(1)
            fake_time[0] = 30.0
            limiter.fill()
            limiter.wait_and_consume(1)

            self.assertEqual(fake_time[0], 60.0)
            self.assertEqual(sleeps, [30.0])

    def test_fill_without_recent_usage_blocks_a_full_minute(self):
        fake_time = [100.0]

        def mock_sleep(seconds):
            fake_time[0] += seconds

        with patch("pipeline_smith.llm.rate_limiter.time.monotonic", side_effect=lambda: fake_time[0]), \
             patch("pipeline_smith.llm.rate_limiter.time.sleep", side_effect=mock_sleep):
            limiter = RateLimiter(limit_per_minute=4, unit="requests")
            limiter.fill()
            limiter.wait_and_consume(1)

            self.assertEqual(fake_time[0], 160.0)

    def test_thread_safety(self):
        limiter = RateLimiter(limit_per_minute=100_000)
        errors = []

        def consume():
            try:
                for _ in range(10):
                    limiter.wait_and_consume(10)
                    limiter.record(5)
            except Exception as error:
                errors.append(error)

        threads = [threading.Thread(target=consume) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5.0)
        self.assertEqual(errors, [], f"Thread safety errors: {errors}")


if __name__ == "__main__":
    unittest.main()
