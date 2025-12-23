from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FileType(Enum):
    """Logical file types used in SLC/ML DF1 PCCC."""

    INTEGER = "N"
    FLOAT = "F"
    BINARY = "B"
    TIMER = "T"
    COUNTER = "C"
    INPUT = "I"
    OUTPUT = "O"
    CONTROL = "R"  # sometimes used for "control" files


# Rockwell PCCC file type codes for protected typed logical read/write.
FILE_TYPE_CODE_BY_LETTER = {
    "N": 0x89,  # integer
    "F": 0x8A,  # float
    "B": 0x85,  # bit
    "T": 0x86,  # timer
    "C": 0x87,  # counter
    "I": 0x8B,  # input
    "O": 0x8C,  # output
    "R": 0x88,  # control
}


def file_type_code(letter: str) -> int:
    try:
        return FILE_TYPE_CODE_BY_LETTER[letter.upper()]
    except KeyError:
        raise ValueError(f"Unsupported file type letter: {letter!r}")


@dataclass(frozen=True)
class Address:
    """Parsed logical address: `N7:0`, `N7:0/3`, `T4:0.ACC`, etc."""

    file_type: FileType
    file_number: int
    element: int
    subelement: int = 0  # often the word index within an element
    bit: int | None = None  # bit index for /x form
    field: str | None = None  # "ACC", "PRE", "EN", "TT", "DN", etc.

    @property
    def letter(self) -> str:
        return self.file_type.value

    def __str__(self) -> str:
        base = f"{self.letter}{self.file_number}:{self.element}"
        if self.subelement:
            base += f".{self.subelement}"
        if self.bit is not None:
            base += f"/{self.bit}"
        if self.field:
            base += f".{self.field}"
        return base
