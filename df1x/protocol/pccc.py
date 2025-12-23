from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Sequence, Tuple

from ..addressing.model import Address, file_type_code
from ..exceptions import Df1PlcError

CMD_PROTECTED_TYPED = 0x0F
REPLY_PROTECTED_TYPED = 0x4F

FNC_PROT_TYPED_LOGICAL_READ_3ADDR = 0xA2
FNC_PROT_TYPED_LOGICAL_WRITE_3ADDR = 0xAA

@dataclass
class PcccRequest:
    """Represents the PCCC payload portion of a DF1 application packet."""

    fnc: int
    data: bytes

@dataclass
class PcccResponse:
    """Represents the PCCC reply payload portion."""

    sts: int
    tns: int
    data: bytes

def build_read_3addr(addr: Address, word_count: int) -> PcccRequest:
    """
    Build a PCCC protected typed logical read (3-address) payload.

    Format (as seen from your working read frames):

        [byte size][file number][file type][element number][sub-element number]

    - byte size: number of bytes following this field in the PCCC data portion
                 (4 address bytes + 2 * number of words)
    """

    ft_code = file_type_code(addr.letter)

    # Byte size = 4 address bytes + 2 bytes per 16-bit word
    size_bytes = 4 + word_count * 2

    data = bytes(
        [
            size_bytes & 0xFF,        # byte size
            addr.file_number & 0xFF,  # file number
            ft_code & 0xFF,           # file type (e.g. 0x89 for N integer)
            addr.element & 0xFF,      # element (low byte)
            addr.subelement & 0xFF,   # sub-element
        ]
    )

    return PcccRequest(
        fnc=FNC_PROT_TYPED_LOGICAL_READ_3ADDR,
        data=data,
    )

def pick_payload_1word(data: bytes) -> bytes:
    # Expected_bytes is always 2 here.
    n = len(data)
    if n == 2:
        return data

    # length-prefixed: [02][lo][hi]
    if n >= 3 and data[0] == 2:
        return data[1:3]

    # 00 <lo> <hi> 00  -> payload is middle two bytes
    if n == 4 and data[0] == 0x00 and data[3] == 0x00:
        return data[1:3]

    candidates = [data[0:2], data[-2:]]

    # Most common locations:
    #candidates.append(data[0:2])        # head
    #candidates.append(data[-2:])        # tail

    # Common single-byte shift cases:
    if n >= 3:
        candidates.append(data[1:3])    # shift +1
        candidates.append(data[-3:-1])  # shift near tail

    # Choose “best” by nonzero count, but DO NOT auto-prefer later on tie.
    best = candidates[0]
    best_score = -1
    for c in candidates:
        if len(c) != 2:
            continue
        score = (1 if c[0] != 0 else 0) + (1 if c[1] != 0 else 0)
        if score > best_score or (score == best_score and c[0] != 0 and best[0] == 0):
            best = c
            best_score = score

    return best

def build_write_3addr(addr: Address, words: Sequence[int]) -> PcccRequest:
    ft_code = file_type_code(addr.letter)
    word_count = len(words)

    if addr.element < 0 or addr.element > 0xFF:
        raise ValueError("3-address write supports element 0..255 only (use 4-address for >255)")

    # Byte size = 4 address bytes + 2 bytes per 16-bit word
    size_bytes = 4 + word_count * 2

    header = bytes(
        [
            size_bytes & 0xFF,         # byte size (bytes after this field)
            addr.file_number & 0xFF,   # file number
            ft_code & 0xFF,            # file type
            addr.element & 0xFF,       # element (1 byte)
            addr.subelement & 0xFF,    # sub-element
        ]
    )

    payload_words = bytearray()
    for w in words:
        w16 = int(w) & 0xFFFF
        payload_words.append(w16 & 0xFF)          # low byte
        payload_words.append((w16 >> 8) & 0xFF)   # high byte

    data = header + bytes(payload_words)
    return PcccRequest(fnc=FNC_PROT_TYPED_LOGICAL_WRITE_3ADDR, data=data)

def parse_read_reply(sts: int, fnc: int, data: bytes, expected_words: int) -> Tuple[int, ...]:
    if sts != 0:
        raise Df1PlcError(sts)
    if expected_words <= 0:
        return tuple()

    expected_bytes = expected_words * 2
    data = data or b""

    # Optional count byte (PCCC often returns byte count)
    if len(data) >= expected_bytes + 1 and data[0] == expected_bytes:
        data = data[1:]

    if len(data) < expected_bytes:
        raise Df1PlcError(sts, f"Read reply data too short: need {expected_bytes}, got {len(data)}")

    payload = data[:expected_bytes]

    words = []
    for j in range(0, expected_bytes, 2):
        lo = payload[j]
        hi = payload[j + 1]
        words.append((hi << 8) | lo)
    return tuple(words)

def words_to_floats(words: Sequence[int]) -> Tuple[float, ...]:
    """Convert a list/tuple of 16-bit words into IEEE754 floats (little-endian)."""
    if len(words) % 2 != 0:
        raise ValueError("Even number of words required to form floats")

    out = []
    for i in range(0, len(words), 2):
        lo = words[i] & 0xFFFF
        hi = words[i + 1] & 0xFFFF
        b = bytes([lo & 0xFF, (lo >> 8) & 0xFF, hi & 0xFF, (hi >> 8) & 0xFF])
        out.append(struct.unpack("<f", b)[0])
    return tuple(out)

def floats_to_words(values: Sequence[float]) -> Tuple[int, ...]:
    """Convert IEEE754 floats into 16-bit words (little-endian)."""
    words = []
    for f in values:
        b = struct.pack("<f", float(f))
        lo = b[0] | (b[1] << 8)
        hi = b[2] | (b[3] << 8)
        words.extend((lo, hi))
    return tuple(words)
