from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class RetryPolicy:
    """Simple retry policy for request-level retries."""

    max_attempts: int = 3
    """Total attempts including the first one."""

    backoff_seconds: float = 0.10 # start with 50ms; if needed try 0.10
    """Sleep between attempts when retrying."""

    def should_retry(self, attempt_index: int) -> bool:
        """Return True if a retry should be attempted.

        attempt_index is 0-based (0 is the first attempt).
        """
        return attempt_index + 1 < self.max_attempts


@dataclass
class Df1Config:
    """Configuration for DF1 clients and transports."""

    # Link-layer addressing
    src: int = 0
    dst: int = 1

    # Timeouts
    request_timeout: float = 1.0
    inter_frame_timeout: float = 0.2

    # Retry behavior
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)

    # Debug / diagnostics
    debug: bool = False
    hex_dump: bool = False

    # Optional custom logger: def logger(level: str, msg: str) -> None
    logger: Optional[Callable[[str, str], None]] = None

    def log(self, level: str, msg: str) -> None:
        if self.logger is not None:
            self.logger(level, msg)
        elif self.debug:
            print(f"[{level}] {msg}")
