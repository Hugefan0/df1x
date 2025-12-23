#!/usr/bin/env python3
from __future__ import annotations

import argparse
import random
import time
import struct

from df1x import Df1Client, SerialTransport, Df1Config


def now() -> float:
    return time.monotonic()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/cu.usbserial-BG00WBKR")
    ap.add_argument("--baud", type=int, default=9600)
    ap.add_argument("--timeout", type=float, default=1.0)
    ap.add_argument("--duration", type=float, default=60.0)  # seconds
    ap.add_argument("--debug", action="store_true")

    # Addresses under test
    ap.add_argument("--timer", default="T4:3")
    ap.add_argument("--counter", default="C5:3")

    # IMPORTANT: pick an unused integer word (NOT N7:0)
    ap.add_argument("--intword", default="N7:15")

    # Write mix
    ap.add_argument("--write_pct", type=float, default=0.35, help="fraction of ops that are writes (0-1)")
    ap.add_argument("--int_write_pct", type=float, default=0.6, help="fraction of writes that go to intword (0-1)")
    ap.add_argument("--stat_every", type=float, default=10.0)

    args = ap.parse_args()

    cfg = Df1Config(request_timeout=1.0, debug=True)
    transport = SerialTransport(port="/dev/cu.usbserial-BG00WBKR", baudrate=9600, bytesize=8, parity="N", stopbits=1, config=cfg)
    client = Df1Client(transport=transport, config=cfg)
    transport.connect()

    t_timer_pre = f"{args.timer}.PRE"
    t_counter_pre = f"{args.counter}.PRE"

    start = now()
    last_stat = start

    ops = reads = writes = 0
    read_ok = write_ok = write_fail = verify_bad = 0

    err_timeout = err_proto = err_plc = err_xport = err_other = 0

    # Optional: seed randomness for repeatability if desired
    random.seed()

    # Prime reads (helps catch wiring/addr mistakes immediately)
    try:
        client.read(args.timer)
        client.read(args.counter)
        client.read(args.intword)
    except Exception as e:
        print(f"[FATAL] initial read failed: {e}")
        return 2

    while True:
        elapsed = now() - start
        if elapsed >= args.duration:
            break

        do_write = (random.random() < args.write_pct)

        try:
            if not do_write:
                # READS
                _ = client.read(args.timer)
                _ = client.read(args.counter)
                _ = client.read(args.intword)
                reads += 3
                read_ok += 3
                ops += 3
            else:
                # WRITES
                writes += 1
                ops += 1

                write_to_int = (random.random() < args.int_write_pct)

                if write_to_int:
                    # Write integer word (signed-safe range)
                    v = random.randint(-2000, 2000)
                    time.sleep(0.02)
                    client.write(args.intword, v)
                    writeTNS = client._tns
                    #print(f"TNS used to write was {writeTNS}")
                    
                    time.sleep(0.2)
                    
                    rb = client.read(args.intword)
                    #readTNS = client._tns
                    #print(f"TNS used to read was {readTNS}")
                    if int(rb) != int(v):
                        exp_le = struct.pack("<h", int(v))   # expected DF1/PCCC word order
                        exp_be = struct.pack(">h", int(v))   # if swapped
                        print(f"[BAD] v={v} exp_le={exp_le.hex(' ')} exp_be={exp_be.hex(' ')} rb={rb}")
                        verify_bad += 1
                        print(f"[BAD] {args.intword} wrote={v} readback={rb}")
                    else:
                        write_ok += 1
                    
                    expected = (writeTNS + 1) & 0xFFFF
                    if expected == 0:
                        expected = 1
                    #if readTNS != expected:
                    #    print(f"[WARN] unexpected sequence: write={writeTNS} read={readTNS} expected={expected}")
                        
                    #if writeTNS == readTNS:
                    #    print("[BAD TNS] read reused the same TNS as write")
                else:
                    # Write PRE to either timer or counter
                    if random.random() < 0.6:
                        v = random.randint(1, 5000)
                        time.sleep(0.2)
                        client.write(t_timer_pre, v)
                        time.sleep(0.2)
                        rb = client.read(t_timer_pre)
                        if int(rb) != int(v):
                            verify_bad += 1
                            print(f"[BAD] {t_timer_pre} wrote={v} readback={rb}")
                        else:
                            write_ok += 1
                    else:
                        v = random.randint(1, 2000)
                        time.sleep(0.2)
                        client.write(t_counter_pre, v)
                        time.sleep(0.2)
                        rb = client.read(t_counter_pre)
                        if int(rb) != int(v):
                            verify_bad += 1
                            print(f"[BAD] {t_counter_pre} wrote={v} readback={rb}")
                        else:
                            write_ok += 1
                    #time.sleep(0.035)

        except Exception as e:
            # Bucket errors by class name to avoid import-coupling here
            write_fail += 1 if do_write else 0
            name = type(e).__name__
            if "Timeout" in name:
                err_timeout += 1
            elif "Protocol" in name:
                err_proto += 1
            elif "Plc" in name:
                err_plc += 1
            elif "Transport" in name:
                err_xport += 1
            else:
                err_other += 1
            if args.debug:
                print(f"[ERR] {name}: {e}")

        # Periodic stats
        if (now() - last_stat) >= args.stat_every:
            last_stat = now()
            rate = ops / max(0.001, elapsed)
            print(
                f"[STAT] elapsed={elapsed:6.1f}s ops={ops} rate={rate:5.2f}/s "
                f"reads={reads} writes={writes} ok={write_ok} "
                f"verify_bad={verify_bad} "
                f"err(timeout/proto/plc/xport/other)="
                f"{err_timeout}/{err_proto}/{err_plc}/{err_xport}/{err_other}"
            )

    elapsed = now() - start
    rate = ops / max(0.001, elapsed)
    print("\n[SUMMARY]")
    print(
        f"elapsed={elapsed:.1f}s ops={ops} rate={rate:.2f}/s "
        f"reads={reads} read_ok={read_ok} "
        f"writes={writes} write_ok={write_ok} write_fail={write_fail} "
        f"verify_bad={verify_bad} "
        f"err(timeout/proto/plc/xport/other)="
        f"{err_timeout}/{err_proto}/{err_plc}/{err_xport}/{err_other}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())