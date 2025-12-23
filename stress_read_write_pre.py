import random
import time
from df1x import Df1Client, SerialTransport, Df1Config

PORT = "/dev/cu.usbserial-BG00WBKR"
BAUD = 9600

T_PRE = "T4:3.PRE"
C_PRE = "C5:3.PRE"

READ_BACK = ["T4:3", "C5:3"]

def main(duration_s: float = 600.0, write_every_n_cycles: int = 10) -> None:
    cfg = Df1Config()
    cfg.baudrate = BAUD
    cfg.debug = False

    transport = SerialTransport(
        port=PORT,
        baudrate=BAUD,
        parity="N",
        stopbits=1,
        bytesize=8,
        #timeout=cfg.request_timeout,
    )

    client = Df1Client(transport=transport, config=cfg)
    transport.connect()

    t0 = time.time()
    cycles = 0
    reads = 0
    writes = 0
    write_ok = 0
    write_fail = 0
    verify_bad = 0
    errors = 0

    last_t_pre = None
    last_c_pre = None

    while transport:
        while (time.time() - t0) < duration_s:
            cycles += 1

            try:
                # periodic writes
                if (cycles % write_every_n_cycles) == 0:
                    # timer PRE: keep modest range so you don’t accidentally create silly timing
                    last_t_pre = random.randint(1, 500)
                    print(f"[WRITE] {T_PRE}={last_t_pre}")
                    client.write(T_PRE, last_t_pre)
                    writes += 1
                    write_ok += 1

                    # counter PRE: any 0..32767 is fine, but keep it sane
                    last_c_pre = random.randint(1, 20000)
                    print(f"[WRITE] {C_PRE}={last_c_pre}")
                    client.write(C_PRE, last_c_pre)
                    writes += 1
                    write_ok += 1

                # reads + verification
                t = client.read("T4:3")
                c = client.read("C5:3")
                reads += 2

                # t/c are dicts like {"PRE":..., "ACC":..., "DN":...}
                if last_t_pre is not None and t.get("PRE") != last_t_pre:
                    verify_bad += 1
                    print(f"[VERIFY_BAD] T4:3.PRE expected={last_t_pre} got={t.get('PRE')}")
                if last_c_pre is not None and c.get("PRE") != last_c_pre:
                    verify_bad += 1
                    print(f"[VERIFY_BAD] C5:3.PRE expected={last_c_pre} got={c.get('PRE')}")

                if cycles % 10 == 0:
                    elapsed = time.time() - t0
                    ops = reads + writes
                    print(
                        f"[STAT] elapsed={elapsed:.1f}s cycles={cycles} ops={ops} "
                        f"reads={reads} writes={writes} ok={write_ok} fail={write_fail} "
                        f"verify_bad={verify_bad} errors={errors}"
                    )

            except Exception as e:
                errors += 1
                write_fail += 1
                print(f"[ERR] cycle={cycles} {type(e).__name__}: {e}")

    elapsed = time.time() - t0
    ops = reads + writes
    print("\n--- FINAL STATS ---")
    print(f"elapsed: {elapsed:.1f}s  cycles: {cycles}")
    print(f"ops: {ops}  ops/s: {ops/elapsed:.2f}" if elapsed > 0 else f"ops: {ops}")
    print(f"reads: {reads}")
    print(f"writes: {writes}")
    print(f"write_ok: {write_ok}")
    print(f"write_fail: {write_fail}")
    print(f"verify_bad: {verify_bad}")
    print(f"errors: {errors}")

if __name__ == "__main__":
    main(duration_s=600.0, write_every_n_cycles=10)