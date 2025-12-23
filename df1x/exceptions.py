class Df1Error(Exception):
    """Base class for all DF1-related errors."""


class Df1Timeout(Df1Error):
    """Timeout waiting for a response from the PLC."""


class Df1TransportError(Df1Error):
    """Underlying transport I/O error."""


class Df1ProtocolError(Df1Error):
    """Broken DF1 frame or unexpected protocol behavior."""


class Df1PlcError(Df1Error):
    """PLC returned a non-zero STS field in the reply."""

    def __init__(self, sts: int, message: str = "") -> None:
        self.sts = sts & 0xFF
        self.message = message or f"PLC status error STS=0x{self.sts:02X}"
        super().__init__(self.message)
