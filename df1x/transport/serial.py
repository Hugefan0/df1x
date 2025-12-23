from __future__ import annotations

import time
from typing import Optional

import serial  # pyserial

from ..config import Df1Config
from ..exceptions import Df1Timeout, Df1TransportError
from ..protocol.frame import DLE, STX, ETX
from .base import Df1Transport


class SerialTransport(Df1Transport):
    """DF1 transport over a serial port using pyserial."""

    def __init__(
        self,
        port: str,
        baudrate: int = 9600,
        bytesize: int = serial.EIGHTBITS,
        parity: str = serial.PARITY_NONE,
        stopbits: int = serial.STOPBITS_ONE,
        config: Optional[Df1Config] = None,
    ) -> None:
        self._port_name = port
        self._baudrate = baudrate
        self._bytesize = bytesize
        self._parity = parity
        self._stopbits = stopbits
        self._config = config or Df1Config()
        self._ser: Optional[serial.Serial] = None

    def connect(self) -> None:
        if self._ser and self._ser.is_open:
            return
        try:
            self._ser = serial.Serial(
                port=self._port_name,
                baudrate=self._baudrate,
                bytesize=self._bytesize,
                parity=self._parity,
                stopbits=self._stopbits,
                timeout=0.01,  # short read timeout; overall deadline handled here
            )
        except Exception as exc:  # pragma: no cover
            raise Df1TransportError(
                f"Failed to open serial port {self._port_name!r}: {exc}"
            ) from exc

    def close(self) -> None:
        if self._ser and self._ser.is_open:
            self._ser.close()

    def is_connected(self) -> bool:
        return bool(self._ser and self._ser.is_open)

    @staticmethod
    def _is_control_only(buf: bytes) -> bool:
        """True if buffer contains only DF1 control pairs like DLE ACK/NAK/ENQ (no STX frame)."""
        if not buf:
            return False
        if bytes([DLE, STX]) in buf:
            return False
        if len(buf) % 2 != 0:
            return False
        allowed = {0x06, 0x15, 0x05}  # ACK, NAK, ENQ
        for i in range(0, len(buf), 2):
            if buf[i] != DLE or buf[i + 1] not in allowed:
                return False
        return True

    @staticmethod
    def _contains_nak(buf: bytes) -> bool:
        for i in range(0, len(buf) - 1):
            if buf[i] == DLE and buf[i + 1] == 0x15:
                return True
        return False

    @staticmethod
    def _extract_complete_frame(buf: bytearray) -> bytes | None:
        start = bytes(buf).find(bytes([DLE, STX]))
        if start == -1:
            return None

        if start > 0:
            del buf[:start]

        data = bytes(buf)

        etx = None
        i = 2
        while i < len(data) - 1:
            if data[i] == DLE:
                nxt = data[i + 1]
                if nxt == DLE:
                    i += 2
                    continue
                if nxt == ETX:
                    etx = i
                    break
            i += 1

        if etx is None:
            return None

        end = etx + 2 + 2  # DLE ETX + CRC(2)
        if len(data) < end:
            return None

        frame_bytes = data[:end]
        del buf[:end]
        return frame_bytes

    def send_and_receive(self, frame: bytes, timeout: Optional[float] = None) -> bytes:
        if not self._ser or not self._ser.is_open:
            raise Df1TransportError("Serial port not open")

        ser = self._ser
        cfg = self._config

        # Clear any stale bytes before sending (only when we are about to transmit).
        # If the caller is doing a follow-up read (frame=b""), do NOT clear the input buffer,
        # otherwise we may discard bytes that arrived slightly after an ACK.
        if frame:
            try:
            # Only clear if there's already a bunch of stale bytes sitting there
                waiting = ser.in_waiting
                if waiting:
                    # tiny pause to allow any in-flight bytes to arrive
                    time.sleep(0.02)
                    waiting2 = ser.in_waiting
                    # If it is not actively increasing, treat as stale and clear
                    if waiting2 == waiting:
                        ser.reset_input_buffer()
            except Exception:
                pass

        # Write outgoing frame (if any)
        if frame:
            if cfg.hex_dump:
                cfg.log("DEBUG", f"TX: {frame.hex(' ')}")
            try:
                ser.write(frame)
                ser.flush()
            # soft drain instead of reset (keeps us from nuking late replies)
            #    while ser.in_waiting:
            #        ser.read(ser.in_waiting)
            except Exception as exc:  # pragma: no cover
                raise Df1TransportError(f"Serial write failed: {exc}") from exc
            #    pass

        raw = bytearray()
        deadline = time.monotonic() + (timeout or cfg.request_timeout)

        # If we receive *some* bytes and then the line goes quiet briefly,
        # return early and let the higher layer decide (control-only vs full DF1 frame).
        silence_gap_s = 0.30
        last_rx: float | None = None

        while time.monotonic() < deadline:
            chunk = ser.read(256)
            now = time.monotonic()

            if chunk:
                raw.extend(chunk)
                last_rx = now

                # If we have a complete frame already, return it immediately.
                frame_bytes = self._extract_complete_frame(raw)
                if frame_bytes is not None:
                    if cfg.hex_dump:
                        cfg.log("DEBUG", f"RX: {frame_bytes.hex(' ')}")
                    return frame_bytes

            # If we have some bytes and the line has been quiet for a moment...
            if raw and last_rx is not None and (now - last_rx) >= silence_gap_s:
                reply = bytes(raw)

                # If we just TRANSMITTED, do NOT treat ACK/NAK/ENQ-only as a reply.
                # It’s link-layer control; the real DF1 frame may still be coming.
                if frame and self._is_control_only(reply):
                    time.sleep(0.001)
                    continue

                # If we saw STX but not a complete frame yet, keep waiting (do NOT early-return).
                if bytes([DLE, STX]) in raw:
                    time.sleep(0.001)
                    continue

                # If caller is doing a follow-up read (frame=b""), it's okay to return
                # whatever arrived (including control-only) so higher layer can decide.
                if cfg.hex_dump:
                    cfg.log("DEBUG", f"RX: {reply.hex(' ')}")
                return reply

            time.sleep(0.001)

        raise Df1Timeout("Timed out waiting for PLC reply")

    def send_ack(self) -> None:
        if not self._ser or not self._ser.is_open:
            return
        try:
            self._ser.write(bytes([DLE, 0x06])) # DLE ACK
            self._ser.flush()
            if self._config.hex_dump:
                self._config.log("DEBUG", "TX: 10 06")
        except Exception:
            pass
