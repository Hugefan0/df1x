import re
from typing import Match

from .model import Address, FileType

_ADDRESS_RE = re.compile(
    r"""
    ^\s*
    (?P<letter>[NBFTCIOR])          # file letter
    (?P<file>\d+)
    :
    (?P<element>\d+)
    (?:\.(?P<subelement>\d+))?      # optional extra word index
    (?:/(?P<bit>\d+))?              # optional bit index
    (?:\.(?P<field>[A-Za-z]+))?     # optional field name (ACC, PRE, DN, etc.)
    \s*$
    """,
    re.VERBOSE,
)


def parse_address(text: str) -> Address:
    m: Match[str] | None = _ADDRESS_RE.match(text)
    if not m:
        raise ValueError(f"Invalid DF1 address: {text!r}")

    letter = m.group("letter").upper()
    file_no = int(m.group("file"))
    element = int(m.group("element"))
    subelement = int(m.group("subelement")) if m.group("subelement") else 0
    bit = int(m.group("bit")) if m.group("bit") else None
    field_raw = m.group("field")
    field = field_raw.upper() if field_raw else None

    return Address(
        file_type=FileType(letter),
        file_number=file_no,
        element=element,
        subelement=subelement,
        bit=bit,
        field=field,
    )
