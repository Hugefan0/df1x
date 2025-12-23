from __future__ import annotations

from dataclasses import dataclass

from ..exceptions import Df1ProtocolError

# Link-layer constants
DLE = 0x10
STX = 0x02
ETX = 0x03

CMD_PROTECTED_TYPED = 0x0F
REPLY_PROTECTED_TYPED = 0x4F

FNC_PROT_TYPED_LOGICAL_READ_3ADDR = 0xA2
FNC_PROT_TYPED_LOGICAL_WRITE_3ADDR = 0xAA

def _stuff_dle(payload: bytes) -> bytes:
    """Duplicate any DLE (0x10) bytes inside the DF1 core payload (DLE stuffing)."""
    if not payload:
        return b""
    out = bytearray()
    for b in payload:
        out.append(b)
        if b == DLE:
            out.append(DLE)
    return bytes(out)


def _unstuff_dle(payload: bytes) -> bytes:
    """Reverse DLE stuffing inside the DF1 core payload."""
    if not payload:
        return b""
    out = bytearray()
    i = 0
    n = len(payload)
    while i < n:
        b = payload[i]
        if b == DLE and i + 1 < n and payload[i + 1] == DLE:
            out.append(DLE)
            i += 2
        else:
            out.append(b)
            i += 1
    return bytes(out)


@dataclass
class Df1AppPacket:
    """DF1 application packet (core bytes inside DLE STX ... DLE ETX)."""

    dst: int
    src: int
    cmd: int
    sts: int
    tns: int
    fnc: int
    data: bytes = b""

    def to_payload_bytes(self) -> bytes:
        """Return the 'core' bytes:

        [DST, SRC, CMD, STS, TNS_lo, TNS_hi, FNC, data...]
        """
        tns_lo = self.tns & 0xFF
        tns_hi = (self.tns >> 8) & 0xFF
        header = bytes(
            [
                self.dst & 0xFF,
                self.src & 0xFF,
                self.cmd & 0xFF,
                self.sts & 0xFF,
                tns_lo,
                tns_hi,
                self.fnc & 0xFF,
            ]
        )
        return header + (self.data or b"")


def _crc16(data: bytes) -> int:
    """
    Standard Allen-Bradley DF1 CRC-16 (polynomial 0xA001, init 0x0000).

    NOTE: For full-duplex DF1, CRC is calculated over the *data bytes*
    and the ETX byte (0x03), not including the DLE bytes.
    """
    crc = 0x0000
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def encode_df1_frame(packet: Df1AppPacket) -> bytes:
    core = packet.to_payload_bytes()      # UNSTUFFED core bytes
    core_wire = _stuff_dle(core)          # STUFFED for wire

    body = bytes([DLE, STX]) + core_wire + bytes([DLE, ETX])

    # CRC over UNSTUFFED core + ETX (no DLE bytes involved)
    crc = _crc16(core + bytes([ETX]))
    return body + bytes([crc & 0xFF, (crc >> 8) & 0xFF])

def _find_dle_etx(frame: bytes, start_after_stx: int) -> int:
    i = start_after_stx
    n = len(frame)
    while i + 1 < n:
        if frame[i] == DLE:
            nxt = frame[i + 1]
            if nxt == DLE:
                i += 2  # stuffed DLE inside payload
                continue
            if nxt == ETX:
                return i  # index of the DLE that begins the terminator
        i += 1
    return -1

def df1_frame_span(buf: bytes) -> tuple[int, int]:
    """
    Return (start, end) indices of the first complete DF1 frame in buf,
    where buf[start:end] is exactly DLE STX ... DLE ETX CRClo CRChi.
    Raises Df1ProtocolError if no complete frame is present.
    """
    start = buf.find(bytes([DLE, STX]))
    if start < 0:
        raise Df1ProtocolError("No DLE STX in received data")

    etx_index = _find_dle_etx(buf, start + 2)
    if etx_index < 0:
        raise Df1ProtocolError("No DLE ETX in received data")

    if len(buf) < etx_index + 4:
        raise Df1ProtocolError("Frame too short for CRC")

    end = etx_index + 4
    return start, end

def decode_df1_frame(frame: bytes) -> Df1AppPacket:
    if not frame:
        raise Df1ProtocolError("Empty frame")

    start = frame.find(bytes([DLE, STX]))
    if start == -1:
        raise Df1ProtocolError("No DLE STX in received data")

    etx_index = _find_dle_etx(frame, start + 2)
    if etx_index == -1:
        raise Df1ProtocolError("No DLE ETX in received data")

    if len(frame) < etx_index + 4:
        raise Df1ProtocolError("Frame too short for CRC")

    body = frame[start : etx_index + 2]
    crc_rx = frame[etx_index + 2] | (frame[etx_index + 3] << 8)

    core_wire = body[2:-2]
    core = _unstuff_dle(core_wire)

    crc_calc = _crc16(core + bytes([ETX]))
    if crc_calc != crc_rx:
        print(f"[WARN] CRC mismatch: got 0x{crc_rx:04X}, expected 0x{crc_calc:04X}")

    if len(core) < 6:
        raise Df1ProtocolError("DF1 core too short")

    dst, src, cmd, sts, tns_lo, tns_hi = core[:6]
    tns = tns_lo | (tns_hi << 8)
    remainder = core[6:]

    if cmd == CMD_PROTECTED_TYPED:
        # Requests always include an FNC byte after TNS
        if not remainder:
            raise Df1ProtocolError("Protected typed frame missing FNC")
        fnc = remainder[0]
        data = remainder[1:]

    elif cmd == REPLY_PROTECTED_TYPED:
        # Replies: do NOT attempt to guess/strip an FNC — it's ambiguous.
        fnc = 0x00
        data = remainder

    else:
        # Other DF1 commands: treat remainder as raw data
        fnc = 0x00
        data = remainder

    return Df1AppPacket(dst=dst, src=src, cmd=cmd, sts=sts, tns=tns, fnc=fnc, data=data)