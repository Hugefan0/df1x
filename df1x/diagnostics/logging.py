from __future__ import annotations

from typing import Iterable


def hexdump(data: bytes | bytearray | memoryview) -> str:
    """Return a grouped hex dump like '10 02 00 01 ...'."""
    return " ".join(f"{b:02X}" for b in bytes(data))


def hexdump_words(words: Iterable[int]) -> str:
    return " ".join(f"{w:04X}" for w in words)
