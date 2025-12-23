#!/usr/bin/env python3
from __future__ import annotations

import time
import traceback
from collections import Counter

from df1x import Df1Client, SerialTransport, Df1Config
from df1x.exceptions import Df1Timeout, Df1TransportError, Df1ProtocolError, Df1PlcError

# -----------------------------
# EDIT THESE
# -----------------------------
PORT = "/dev/cu.usbserial-BG00WBKR"
BAUD = 9600           # change if your channel-0 differs
PARITY = "N"           # "N", "E", or "O"
STOPBITS = 1
BYTESIZE = 8

DST = 0x00             # PLC station
SRC = 0x01             # PC station (keep as your known-good)
# -----------------------------

# What to hammer
READ_LIST = [
    ("N7:0", 1),
    #("S2:1", 1),
    ("T4:1", 1),
    ("T4:2", 1),
    ("C5:1", 1),
    ("C5:2", 1),
    ("C5:3", 1),
]

# A “safe-ish” write target. If you have a dedicated scratch integer, use it.
# If you DON'T want any writes, set ENABLE_WRITES = False.
ENABLE_WRITES = True
WRITE_TARGET = "N7:15"   # <-- change to a scratch word you can safely toggle
WRITE_VALUES = [0, 1, 2, 3, 10, 123, 321, 1000, 1234]


def make_client() -> Df1Client:
    cfg = Df1Config(
        dst=DST,
        src=SRC,
        debug=False,                 # turn True if you want frame logs
        request_timeout=1.0,
        inter_frame_timeout=0.20,
        #debug=False, 
        #hex_dump=True
    )
    transport = SerialTransport(
        port=PORT,
        baudrate=BAUD,
        parity=PARITY,
        stopbits=STOPBITS,
        bytesize=BYTESIZE,
    )
    transport.connect()
    return Df1Client(transport=transport, config=cfg)


def main() -> None:
    client = make_client()
    
    # If your SerialTransport supports context management, use it.
    # Otherwise, just run; your transport likely opens lazily.
    stats = Counter()
    start = time.time()
    last_print = start

    write_i = 0
    cycle = 0

    print("Starting DF1x stress test")
    print(f"PORT={PORT} BAUD={BAUD} PARITY={PARITY} STOPBITS={STOPBITS} BYTESIZE={BYTESIZE}")
    print(f"DST=0x{DST:02X} SRC=0x{SRC:02X}")
    print(f"Reads: {len(READ_LIST)} items | Writes: {ENABLE_WRITES} -> {WRITE_TARGET}")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            cycle += 1

            # ---- READ PHASE ----
            for addr, count in READ_LIST:
                try:
                    _ = client.read(addr, count=count)
                    stats["read_ok"] += 1
                except Df1Timeout:
                    stats["timeout"] += 1
                except Df1TransportError:
                    stats["transport_err"] += 1
                except Df1ProtocolError:
                    stats["protocol_err"] += 1
                except Df1PlcError:
                    stats["plc_err"] += 1
                except Exception:
                    stats["unexpected"] += 1
                    print("\n[UNEXPECTED EXCEPTION during READ]")
                    print(f"addr={addr}")
                    traceback.print_exc()

            # ---- WRITE PHASE (optional) ----
            if ENABLE_WRITES:
                try:
                    val = WRITE_VALUES[write_i % len(WRITE_VALUES)]
                    write_i += 1
                    client.write(WRITE_TARGET, val)
                    stats["write_ok"] += 1

                    # readback check (optional but useful)
                    rb = client.read(WRITE_TARGET)
                    if int(rb) == int(val):
                        stats["write_verify_ok"] += 1
                    else:
                        stats["write_verify_mismatch"] += 1
                        print(f"[VERIFY MISMATCH] wrote={val} readback={rb}")

                except Df1Timeout:
                    stats["timeout"] += 1
                except Df1TransportError:
                    stats["transport_err"] += 1
                except Df1ProtocolError:
                    stats["protocol_err"] += 1
                except Df1PlcError:
                    stats["plc_err"] += 1
                except Exception:
                    stats["unexpected"] += 1
                    print("\n[UNEXPECTED EXCEPTION during WRITE]")
                    traceback.print_exc()

            # ---- HEARTBEAT PRINT ----
            now = time.time()
            if now - last_print >= 5.0:
                elapsed = now - start
                r_ok = stats["read_ok"]
                w_ok = stats["write_ok"]
                rate = (r_ok + w_ok) / elapsed if elapsed > 0 else 0.0
                print(
                    f"t={elapsed:7.1f}s cycles={cycle:6d} "
                    f"read_ok={r_ok} write_ok={w_ok} "
                    f"timeout={stats['timeout']} proto={stats['protocol_err']} "
                    f"plc={stats['plc_err']} xport={stats['transport_err']} "
                    f"verify_bad={stats['write_verify_mismatch']} "
                    f"rate={rate:6.1f} ops/s"
                )
                last_print = now

            # small pacing so we don’t saturate your USB/PLC too hard
            time.sleep(0.00)

    except KeyboardInterrupt:
        pass
    finally:
        elapsed = time.time() - start
        print("\n--- FINAL STATS ---")
        print(f"elapsed: {elapsed:.1f}s  cycles: {cycle}")
        for k in sorted(stats.keys()):
            print(f"{k:22s} {stats[k]}")
        print("-------------------")


if __name__ == "__main__":
    main()