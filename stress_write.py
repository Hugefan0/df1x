from __future__ import annotations

import time
import random
import traceback
from dataclasses import dataclass
from typing import Dict, Any, Optional

from df1x import Df1Client, SerialTransport, Df1Config


@dataclass
class Stats:
    reads: int = 0
    writes: int = 0
    write_ok: int = 0
    write_fail: int = 0
    verify_bad: int = 0
    timeout: int = 0
    proto: int = 0
    plc: int = 0
    xport: int = 0
    other: int = 0

    def summary(self, elapsed_s: float) -> str:
        ops = self.reads + self.writes
        ops_s = (ops / elapsed_s) if elapsed_s > 0 else 0.0
        return (
            f"[SUMMARY] elapsed={elapsed_s:.1f}s ops={ops} ops/s={ops_s:.2f} "
            f"reads={self.reads} writes={self.writes} "
            f"write_ok={self.write_ok} write_fail={self.write_fail} verify_bad={self.verify_bad} "
            f"timeout={self.timeout} proto={self.proto} plc={self.plc} xport={self.xport} other={self.other}"
        )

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

def now_ms() -> int:
    return int(time.time() * 1000)

def main() -> None:


    # ---- USER SETTINGS ----

    client = make_client()

    # -----------------------
    
    duration_s = 120          # total run time
    read_interval_s = 0.05   # 20 reads/sec-ish
    write_interval_s = 1.0   # 1 write/sec (safe + observable)

    # Targets: pick elements that are safe to modify.
    # Use the exact addresses your client already supports.
    timer = "T4:3"
    counter = "C5:3"

    # What to write
    write_pre = True
    write_acc = True  # start False; flip True after PRE proves stable

    # Write ranges
    pre_range_timer = (10, 500)     # PRE for timer
    pre_range_counter = (10, 20000) # PRE for counter
    acc_range_timer = (0, 500)      # ACC for timer (if enabled)
    acc_range_counter = (0, 20000)  # ACC for counter (if enabled)

    # Verification tolerance (integers, so exact match expected)
    verify_retries = 3
    verify_sleep_s = 0.05

    stats = Stats()
    t0 = time.time()
    next_read = time.time()
    next_write = time.time()

    # Cache last known values to reduce pointless writes
    last_written: Dict[str, Dict[str, int]] = {
        timer: {},
        counter: {},
    }

    print("[INFO] Starting stress write test")
    print(f"[INFO] port={PORT} baud={BAUD} duration={duration_s}s")
    print(f"[INFO] timer={timer} counter={counter} write_pre={write_pre} write_acc={write_acc}")
    print("")

    try:
        while True:
            t = time.time()
            if (t - t0) >= duration_s:
                break

            # ---- READ LOOP ----
            if t >= next_read:
                next_read += read_interval_s
                try:
                    tv = client.read(timer)      # dict
                    cv = client.read(counter)    # dict
                    stats.reads += 2

                    # Light sanity print occasionally
                    if stats.reads % 200 == 0:
                        print(
                            f"[READ] {timer} EN={tv.get('EN')} TT={tv.get('TT')} DN={tv.get('DN')} PRE={tv.get('PRE')} ACC={tv.get('ACC')} | "
                            f"{counter} CU={cv.get('CU')} CD={cv.get('CD')} DN={cv.get('DN')} PRE={cv.get('PRE')} ACC={cv.get('ACC')}"
                        )

                except Exception as e:
                    categorize_exc(e, stats)
                    print(f"[READ-ERR] {type(e).__name__}: {e}")

            # ---- WRITE LOOP ----
            if t >= next_write:
                next_write += write_interval_s
                do_one_write_cycle(
                    client=client,
                    stats=stats,
                    timer=timer,
                    counter=counter,
                    write_pre=write_pre,
                    write_acc=write_acc,
                    pre_range_timer=pre_range_timer,
                    pre_range_counter=pre_range_counter,
                    acc_range_timer=acc_range_timer,
                    acc_range_counter=acc_range_counter,
                    last_written=last_written,
                    verify_retries=verify_retries,
                    verify_sleep_s=verify_sleep_s,
                )

    finally:
        elapsed = time.time() - t0
        print("")
        print(stats.summary(elapsed))


def do_one_write_cycle(
    *,
    client: Df1Client,
    stats: Stats,
    timer: str,
    counter: str,
    write_pre: bool,
    write_acc: bool,
    pre_range_timer,
    pre_range_counter,
    acc_range_timer,
    acc_range_counter,
    last_written: Dict[str, Dict[str, int]],
    verify_retries: int,
    verify_sleep_s: float,
) -> None:
    # Choose which target + field to write this cycle
    targets = []
    if write_pre:
        targets += [(timer, "PRE"), (counter, "PRE")]
    if write_acc:
        targets += [(timer, "ACC"), (counter, "ACC")]
    if not targets:
        return

    addr, field = random.choice(targets)

    if addr == timer and field == "PRE":
        val = random.randint(*pre_range_timer)
    elif addr == counter and field == "PRE":
        val = random.randint(*pre_range_counter)
    elif addr == timer and field == "ACC":
        val = random.randint(*acc_range_timer)
    else:  # counter ACC
        val = random.randint(*acc_range_counter)

    # Skip repeating same value
    if last_written.get(addr, {}).get(field) == val:
        return

    full = f"{addr}.{field}"

    # Perform write
    stats.writes += 1
    try:
        client.write(full, val)
        stats.write_ok += 1
        last_written.setdefault(addr, {})[field] = val
        print(f"[WRITE] {full}={val}")
    except Exception as e:
        stats.write_fail += 1
        categorize_exc(e, stats)
        print(f"[WRITE-ERR] {full}={val} -> {type(e).__name__}: {e}")
        return

    # Verify readback
    ok = False
    for _ in range(verify_retries):
        try:
            got = client.read(full)
            stats.reads += 1
            if int(got) == int(val):
                ok = True
                break
        except Exception as e:
            categorize_exc(e, stats)
        time.sleep(verify_sleep_s)

    if not ok:
        stats.verify_bad += 1
        try:
            cur = client.read(addr)  # dict
            stats.reads += 1
            print(f"[VERIFY-BAD] {full} wrote={val} got={cur.get(field)} full={cur}")
        except Exception as e:
            categorize_exc(e, stats)
            print(f"[VERIFY-BAD] {full} wrote={val} (could not read dict) err={type(e).__name__}: {e}")


def categorize_exc(e: Exception, stats: Stats) -> None:
    name = type(e).__name__
    # We don't import df1x exception types here to keep it simple if names differ across versions.
    if "Timeout" in name:
        stats.timeout += 1
    elif "Protocol" in name:
        stats.proto += 1
    elif "Plc" in name:
        stats.plc += 1
    elif "Transport" in name:
        stats.xport += 1
    else:
        stats.other += 1


if __name__ == "__main__":
    main()