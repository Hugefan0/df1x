from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional


class Df1Transport(ABC):
    """Abstract base for DF1 transports."""

    @abstractmethod
    def connect(self) -> None:
        ...

    @abstractmethod
    def close(self) -> None:
        ...

    @abstractmethod
    def is_connected(self) -> bool:
        ...

    @abstractmethod
    def send_and_receive(
        self, frame: bytes, timeout: Optional[float] = None
    ) -> bytes:
        """Send a full DF1 frame and return bytes read (one or more frames)."""
        ...
