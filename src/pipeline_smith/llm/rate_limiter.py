import logging
import threading
import time
from dataclasses import dataclass
from typing import List

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Usage:
    """Amount of the limit used at a time.monotonic() moment."""

    at: float
    amount: int


class RateLimiter:
    """Thread-safe sliding-window rate limiter per minute, counting any unit (tokens, requests)."""

    def __init__(self, limit_per_minute: int, unit: str = "tokens"):
        self.limit_per_minute = limit_per_minute
        self.unit = unit
        self._lock = threading.Lock()
        self._recent_usage: List[Usage] = []
        self._full_until = 0.0

    def _purge_expired(self):
        cutoff = time.monotonic() - 60.0
        self._recent_usage = [usage for usage in self._recent_usage if usage.at > cutoff]

    def wait_and_consume(self, requested: int):
        """Block until requested fits in what is left of the per-minute limit, then take it."""
        while True:
            with self._lock:
                self._purge_expired()
                used_last_minute = sum(usage.amount for usage in self._recent_usage)
                remaining = self.limit_per_minute - used_last_minute
                if time.monotonic() < self._full_until:
                    resume_at = self._full_until
                elif requested <= remaining:
                    self._recent_usage.append(Usage(at=time.monotonic(), amount=requested))
                    return
                else:
                    excess = requested - remaining
                    freed = 0
                    for usage in self._recent_usage:
                        freed += usage.amount
                        if freed >= excess:
                            break
                    resume_at = usage.at + 60.0
            sleep_seconds = max(0.1, resume_at - time.monotonic())
            logger.info(f"Rate limit: waiting {sleep_seconds:.1f}s ({used_last_minute} {self.unit} used in the last minute)")
            time.sleep(sleep_seconds)

    def fill(self):
        """Let nothing through until the oldest usage of the last minute drops out, e.g. after the service
        rejects a call for its rate limit. With no usage in the last minute, for a full minute."""
        with self._lock:
            self._purge_expired()
            window_start = self._recent_usage[0].at if self._recent_usage else time.monotonic()
            self._full_until = window_start + 60.0

    def record(self, used: int):
        """Record extra usage after the fact (e.g. output tokens once a call completes)."""
        with self._lock:
            self._recent_usage.append(Usage(at=time.monotonic(), amount=used))
