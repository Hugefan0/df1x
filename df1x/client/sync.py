from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple, Union

from ..addressing.model import Address, FileType
from ..addressing.parser import parse_address
from ..config import Df1Config
from ..exceptions import (
    Df1Error,
    Df1PlcError,
    Df1ProtocolError,
    Df1Timeout,
    Df1TransportError,
)
from ..protocol.frame import (
    Df1AppPacket,
    DLE, STX,
    decode_df1_frame,
    encode_df1_frame,
)
from ..protocol.pccc import (
    CMD_PROTECTED_TYPED,
    REPLY_PROTECTED_TYPED,
    PcccRequest,
    build_read_3addr,
    build_write_3addr,
    floats_to_words,
    parse_read_reply,
    words_to_floats,
)
from ..transport.base import Df1Transport


Number = Union[int, float]


@dataclass
class Df1Client:
    """Synchronous DF1 / PCCC client."""

    transport: Df1Transport
    config: Df1Config = field(default_factory=Df1Config)

    def __post_init__(self) -> None:
        t = random.getrandbits(16)
        if t == 0:
            t = 1
        self._tns = t & 0xFFFF

    def _next_tns(self) -> int:
        self._tns = (self._tns + 1) & 0xFFFF
        if self._tns == 0:
            self._tns = 1
        return self._tns

    def _log(self, level: str, msg: str) -> None:
        self.config.log(level, msg)

    def _build_app_packet(self, pccc: PcccRequest, tns: int) -> Df1AppPacket:
        return Df1AppPacket(
            dst=self.config.dst,
            src=self.config.src,
            cmd=CMD_PROTECTED_TYPED,
            sts=0,
            tns=tns,
            fnc=pccc.fnc,
            data=pccc.data,
        )
        
    def _first_df1_frame_only(self, buf: bytes) -> bytes:
        """
        Return only the first complete DF1 frame (DLE STX ... DLE ETX CRClo CRChi)
        found in buf. If no frame is present, return buf unchanged.
        """
        try:
            from ..protocol.frame import df1_frame_span
            start, end = df1_frame_span(buf)
            return buf[start:end]
        except Exception:
            return buf
        
        
    def _is_pure_control_stream(self, buf: bytes) -> bool:
        """Return True if buf is just repeated DLE+ACK/NAK/ENQ pairs."""
        if not buf or (len(buf) % 2) != 0:
            return False

        for i in range(0, len(buf), 2):
            if buf[i] != DLE:
                return False
            if buf[i + 1] not in (0x06, 0x15, 0x05):  # ACK, NAK, ENQ
                return False
        return True

    def _send_pccc(self, pccc: PcccRequest, expected_words: int) -> Tuple[int, ...]:
        last_exc: Exception | None = None
        policy = self.config.retry_policy

        for attempt in range(policy.max_attempts):
            tns = self._next_tns()
            pkt = self._build_app_packet(pccc, tns)
            frame = encode_df1_frame(pkt)

            try:
                raw_reply = self.transport.send_and_receive(
                    frame, timeout=self.config.request_timeout
                )

                # Handle leading link-layer control bytes before the real DF1 frame.
                for _ in range(3):  # allow a few control-only cycles
                    if bytes([DLE, STX]) in raw_reply:
                        break  # we've got a real frame in there

                    if not self._is_pure_control_stream(raw_reply):
                        break  # not pure control -> don't keep looping

                    extra = self.transport.send_and_receive(
                        b"", timeout=self.config.inter_frame_timeout
                    )
                    if not extra:
                        break
                    raw_reply += extra

                # If we only received control bytes and it includes a NAK, fail fast (retry).

                if self._is_pure_control_stream(raw_reply) and bytes([DLE, 0x15]) in raw_reply:

                    raise Df1ProtocolError("NAK received from PLC (link-layer)")

                raw_reply = self._first_df1_frame_only(raw_reply)
                reply_pkt = decode_df1_frame(raw_reply)
                
                if reply_pkt.cmd != REPLY_PROTECTED_TYPED:
                    raise Df1ProtocolError(
                        f"Unexpected reply CMD: 0x{reply_pkt.cmd:02X}"
                    )

                if reply_pkt.tns != tns:
                    # Late/stale reply from a previous request. Keep reading briefly for the matching TNS.
                    if self.config.debug:
                        self.config.log(
                            "WARNING",
                            f"Stale reply (TNS 0x{reply_pkt.tns:04X}) while waiting for 0x{tns:04X}; continuing to wait",
                        )
                    matched = False
                    for _ in range(5):
                        extra = self.transport.send_and_receive(b"", timeout=self.config.inter_frame_timeout)
                        if not extra:
                            continue
                        if self._is_pure_control_stream(extra) and bytes([DLE, 0x15]) in extra:
                            raise Df1ProtocolError("NAK received from PLC (link-layer)")
                        try:
                            extra = self._first_df1_frame_only(extra)
                            nxt = decode_df1_frame(extra)
                        except Exception:
                            continue
                        if nxt.cmd == REPLY_PROTECTED_TYPED and nxt.tns == tns:
                            reply_pkt = nxt
                            matched = True
                            break
                    if not matched:
                        raise Df1ProtocolError(
                            f"TNS mismatch: sent 0x{tns:04X}, got 0x{reply_pkt.tns:04X}"
                        )
                try:
                    send_ack = getattr(self.transport, "send_ack", None)
                    if callable(send_ack):
                        send_ack()
                except Exception:
                    pass

                # Some PLCs echo the PCCC function byte in replies; others don't.
                data = reply_pkt.data or b""
                expected_bytes = expected_words * 2
                
                # Only strip echoed FNC if it makes the data length match what we expect.
                if len(data) == expected_bytes + 1 and data[0] == pccc.fnc:
                    data = data[1:]
                
                #if data and data[0] == pccc.fnc:
                #    data = data[1:]

                return parse_read_reply(
                    sts=reply_pkt.sts,
                    fnc=reply_pkt.fnc,
                    data=data,
                    expected_words=expected_words,
                )

            except (Df1Timeout, Df1TransportError, Df1ProtocolError, Df1PlcError) as exc:
                last_exc = exc
                self._log("WARNING", f"PCCC attempt {attempt+1} failed: {exc}")
                
                if policy.should_retry(attempt):
                    time.sleep(policy.backoff_seconds)
                    continue
                break

        assert last_exc is not None
        raise last_exc

    def _send_pccc_write(self, pccc: PcccRequest) -> None:
        last_exc: Exception | None = None
        policy = self.config.retry_policy

        for attempt in range(policy.max_attempts):
            tns = self._next_tns()
            pkt = self._build_app_packet(pccc, tns)
            frame = encode_df1_frame(pkt)

            try:
                raw_reply = self.transport.send_and_receive(
                    frame, timeout=self.config.request_timeout
                )

                # Handle leading link-layer control bytes before the real DF1 frame.
                for _ in range(3):
                    if bytes([DLE, STX]) in raw_reply:
                        break

                    if not self._is_pure_control_stream(raw_reply):
                        break

                    extra = self.transport.send_and_receive(
                        b"", timeout=self.config.inter_frame_timeout
                    )
                    if not extra:
                        break
                    raw_reply += extra

                # If we only received control bytes and it includes a NAK, fail fast (retry).

                if self._is_pure_control_stream(raw_reply) and bytes([DLE, 0x15]) in raw_reply:

                    raise Df1ProtocolError("NAK received from PLC (link-layer)")

                raw_reply = self._first_df1_frame_only(raw_reply)
                reply_pkt = decode_df1_frame(raw_reply)
                if self.config.debug:
                    self._log(
                        "DEBUG",
                        f"Write reply: DST={reply_pkt.dst} SRC={reply_pkt.src} CMD=0x{reply_pkt.cmd:02X} "
                        f"STS=0x{reply_pkt.sts:02X} TNS=0x{reply_pkt.tns:04X} "
                        f"data_len={len(reply_pkt.data or b'')}"
                        )

                if reply_pkt.cmd != REPLY_PROTECTED_TYPED:
                    raise Df1ProtocolError(
                        f"Unexpected reply CMD: 0x{reply_pkt.cmd:02X}"
                    )

                if reply_pkt.sts != 0:
                    if reply_pkt.tns != tns:
                        self._log(
                            "WARNING",
                            f"Write STS=0x{reply_pkt.sts:02X} with TNS mismatch: "
                            f"sent 0x{tns:04X}, got 0x{reply_pkt.tns:04X}",
                        )
                    raise Df1PlcError(reply_pkt.sts)

                if reply_pkt.tns != tns:
                    # Late/stale reply from a previous request. Keep reading briefly for the matching TNS.
                    self.config.log(
                        "WARNING",
                        f"Stale reply (TNS 0x{reply_pkt.tns:04X}) while waiting for 0x{tns:04X}; continuing to wait",
                    )
                    matched = False
                    for _ in range(5):
                        extra = self.transport.send_and_receive(b"", timeout=self.config.inter_frame_timeout)
                        if not extra:
                            continue
                        if self._is_pure_control_stream(extra) and bytes([DLE, 0x15]) in extra:
                            raise Df1ProtocolError("NAK received from PLC (link-layer)")
                        try:
                            extra = self._first_df1_frame_only(extra)
                            nxt = decode_df1_frame(extra)
                        except Exception:
                            continue
                        if nxt.cmd == REPLY_PROTECTED_TYPED and nxt.tns == tns:
                            reply_pkt = nxt
                            matched = True
                            break
                    if not matched:
                        raise Df1ProtocolError(
                            f"TNS mismatch: sent 0x{tns:04X}, got 0x{reply_pkt.tns:04X}"
                        )
                try:
                    send_ack = getattr(self.transport, "send_ack", None)
                    if callable(send_ack):
                        send_ack()
                except Exception:
                    pass

                return

            except (Df1Timeout, Df1TransportError, Df1ProtocolError, Df1PlcError) as exc:
                last_exc = exc
                self._log("WARNING", f"PCCC write attempt {attempt+1} failed: {exc}")
                if policy.should_retry(attempt):
                    time.sleep(policy.backoff_seconds)
                    continue
                break

        assert last_exc is not None
        raise last_exc

    def _read_words(self, addr: Address, word_count: int) -> Tuple[int, ...]:
        req = build_read_3addr(addr, word_count)
        return self._send_pccc(req, expected_words=word_count)

    def _write_words(self, addr: Address, words: Sequence[int]) -> None:
        req = build_write_3addr(addr, words)
        self._send_pccc_write(req)

    def read(self, address: str, count: int = 1) -> Union[Number, List[Number]]:
        addr = parse_address(address)

        if addr.file_type in (FileType.TIMER, FileType.COUNTER):
            if count != 1:
                raise Df1Error("Timer/counter reads only support count=1")
            result = self._read_timer_counter(addr)
            if addr.field:
                key = addr.field.upper()
                return result[key]
            return result

        if addr.bit is not None:
            words = self._read_words(addr, 1)
            bit_val = (words[0] >> addr.bit) & 1
            return bit_val

        if addr.file_type == FileType.FLOAT:
            word_count = count * 2
            words = self._read_words(addr, word_count)
            floats = list(words_to_floats(words))
            return floats[0] if count == 1 else floats

        words = self._read_words(addr, count)
        ints = [w if w < 0x8000 else w - 0x10000 for w in words]
        return ints[0] if count == 1 else ints

    def write(self, address: str, value: Union[Number, Sequence[Number]]) -> None:
        addr = parse_address(address)

        if addr.file_type in (FileType.TIMER, FileType.COUNTER):
            self._write_timer_counter(addr, value)
            return

        if addr.bit is not None:
            parent_addr = Address(
                file_type=addr.file_type,
                file_number=addr.file_number,
                element=addr.element,
                subelement=addr.subelement,
            )
            words = list(self._read_words(parent_addr, 1))
            bit_index = addr.bit
            if isinstance(value, Sequence):
                raise Df1Error("Single bit write expects scalar value")
            if value:
                words[0] |= 1 << bit_index
            else:
                words[0] &= ~(1 << bit_index)
            self._write_words(parent_addr, words)
            return

        if addr.file_type == FileType.FLOAT:
            if isinstance(value, Sequence):
                floats = [float(v) for v in value]
            else:
                floats = [float(value)]
            words = floats_to_words(floats)
            self._write_words(addr, words)
            return

        if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
            words = [int(v) & 0xFFFF for v in value]
        else:
            words = [int(value) & 0xFFFF]
        self._write_words(addr, words)

    def _read_timer_counter(self, addr: Address) -> dict:
        base_addr = Address(
            file_type=addr.file_type,
            file_number=addr.file_number,
            element=addr.element,
            subelement=0,
        )
        status, pre, acc = self._read_words(base_addr, 3)

        b15 = bool((status >> 15) & 1)
        b14 = bool((status >> 14) & 1)
        dn  = bool((status >> 13) & 1)

        if addr.file_type == FileType.TIMER:
            result = {"EN": b15, "TT": b14, "DN": dn, "PRE": pre, "ACC": acc}
            tag = f"T{addr.file_number}:{addr.element}"
        elif addr.file_type == FileType.COUNTER:
            result = {"CU": b15, "CD": b14, "DN": dn, "PRE": pre, "ACC": acc}
            tag = f"C{addr.file_number}:{addr.element}"
        else:
            raise Df1Error(f"Not a timer/counter address: {addr.file_type}")

        print(f"RAW {tag} status={status:#06x} bits={status:016b} acc={acc} pre={pre}")
        print(f"RAW {tag} words = {[hex(w & 0xFFFF) for w in (status, pre, acc)]}")

        return result

    def _write_timer_counter(self, addr: Address, value: Union[Number, Sequence[Number]]) -> None:
        base_addr = Address(
            file_type=addr.file_type,
            file_number=addr.file_number,
            element=addr.element,
            subelement=0,
        )

        status, pre, acc = list(self._read_words(base_addr, 3))  # <-- correct order

        field = (addr.field or "").upper() if addr.field else None

        # Numeric writes
        if field in (None, "ACC"):
            if isinstance(value, Sequence):
                raise Df1Error("ACC write expects scalar value")
            acc = int(value) & 0xFFFF

        elif field == "PRE":
            if isinstance(value, Sequence):
                raise Df1Error("PRE write expects scalar value")
            pre = int(value) & 0xFFFF

        # Bit writes (if you choose to allow them)
        elif addr.file_type == FileType.TIMER and field in ("EN", "TT", "DN"):
            bit_map = {"EN": 15, "TT": 14, "DN": 13}
            bit_index = bit_map[field]

            if isinstance(value, Sequence):
                raise Df1Error(f"{field} bit write expects scalar value")

            if value:
                status |= 1 << bit_index
            else:
                status &= ~(1 << bit_index)

        elif addr.file_type == FileType.COUNTER and field in ("CU", "CD", "DN"):
            bit_map = {"CU": 15, "CD": 14, "DN": 13}
            bit_index = bit_map[field]

            if isinstance(value, Sequence):
                raise Df1Error(f"{field} bit write expects scalar value")

            if value:
                status |= 1 << bit_index
            else:
                status &= ~(1 << bit_index)

        else:
            raise Df1Error(f"Unsupported timer/counter field: {addr.field!r}")

        self._write_words(base_addr, [status, pre, acc])  # <-- correct order
