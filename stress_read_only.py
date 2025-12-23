import time
from df1x import Df1Client, SerialTransport, Df1Config

PORT = "COM5"
BAUD = 9600
DST = 0x00
SRC = 0x01

TAGS = [
    "T4:1",
    "T4:2",
    "C5:1",
    "C5:2",
    "C5:3",
]

def main() -> None:
    duration_s: float = 120.0
    cfg = Df1Config(
        dst=DST,
        src=SRC,
        debug=False,
        request_timeout=1.0,
        inter_frame_timeout=0.20,
        )
    cfg.baudrate = BAUD
    cfg.debug = False  # set True if you want frame-level logs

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
    read_ok = 0
    errors = 0

    while transport:
        while (time.time() - t0) < duration_s:
            cycles += 1
            try:
                for tag in TAGS:
                    _ = client.read(tag)  # returns dict for timers/counters
                    read_ok += 1

            except Exception as e:
                errors += 1
                print(f"[ERR] cycle={cycles} {type(e).__name__}: {e}")

            if cycles % 10 == 0:
                elapsed = time.time() - t0
                print(f"[STAT] elapsed={elapsed:.1f}s cycles={cycles} read_ok={read_ok} errors={errors}")

    elapsed = time.time() - t0
    print("\n--- FINAL STATS ---")
    print(f"elapsed: {elapsed:.1f}s  cycles: {cycles}")
    print(f"read_ok: {read_ok}")
    print(f"errors:  {errors}")

if __name__ == "__main__":
    main()