#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional



def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def env_fingerprint(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "timestamp": now_iso(),
        "hostname": platform.node(),
        "os": platform.system(),
        "os_version": platform.version(),
        "release": platform.release(),
        "machine": platform.machine(),
        "arch": platform.architecture()[0],
        "python": sys.version.replace("\n", " "),
        "executable": sys.executable,
    }
    if extra:
        info.update(extra)
    return info


def open_daily_logs(base_dir: Path, prefix: str):
    """
    Returns: (txt_path, csv_path, txt_file_handle, csv_writer)
    """
    ensure_dir(base_dir)
    date_tag = datetime.now().strftime("%Y-%m-%d")
    txt_path = base_dir / f"{prefix}_{date_tag}.log"
    csv_path = base_dir / f"{prefix}_{date_tag}.csv"

    txt_f = open(txt_path, "a", encoding="utf-8")

    csv_exists = csv_path.exists()
    csv_f = open(csv_path, "a", newline="", encoding="utf-8")
    writer = csv.DictWriter(
        csv_f,
        fieldnames=[
            "timestamp",
            "iteration",
            "tns",
            "before",
            "written",
            "after",
            "ok",
            "elapsed_ms",
            "error",
        ],
    )
    if not csv_exists:
        writer.writeheader()

    return txt_path, csv_path, txt_f, csv_f, writer


def log_txt(fh, msg: str) -> None:
    fh.write(msg.rstrip() + "\n")
    fh.flush()


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="DF1 cross-platform write+readback stress test")
    ap.add_argument("--port", required=True, help="Serial port (e.g. COM3, /dev/ttyUSB0, /dev/tty.usbserial-xxxx)")
    ap.add_argument("--baud", type=int, default=19200)
    ap.add_argument("--parity", default="N", choices=["N", "E", "O"])
    ap.add_argument("--stopbits", type=int, default=1, choices=[1, 2])
    ap.add_argument("--bytesize", type=int, default=8, choices=[7, 8])

    ap.add_argument("--dst", type=int, default=1, help="PLC station/node (destination)")
    ap.add_argument("--src", type=int, default=0, help="Host station/node (source)")

    ap.add_argument("--addr", default="N7:1", help="Address to test (e.g. N7:1)")
    ap.add_argument("--count", type=int, default=2000, help="Iterations")
    ap.add_argument("--delay", type=float, default=0.02, help="Delay between iterations (seconds)")
    ap.add_argument("--start", type=int, default=0, help="Starting value to write (increments each iteration)")
    ap.add_argument("--wrap", type=int, default=0, help="If >0, wrap written value modulo this (e.g. 32768 or 65536)")

    ap.add_argument("--logdir", default="logs", help="Directory for log outputs")
    ap.add_argument("--prefix", default="df1_cross_test", help="Log file prefix")

    # If your library supports it, this helps keep output sane:
    ap.add_argument("--hex-on-ok", action="store_true", help="Also print hex frames even on success (noisy)")
    return ap.parse_args()


def main() -> int:
    args = parse_args()

    # ----- IMPORT YOUR DF1 CLIENT HERE -----
    # Adjust these imports to match your project structure.
    # Example (placeholder):
    #
    # from df1x.client import Df1Client
    #
    try:
        from df1x.client import Df1Client  # <-- change if your module path differs
    except Exception as e:
        print("ERROR: Could not import Df1Client. Edit the import near the top of the script.")
        print(f"Import error: {e}")
        return 2

    logdir = Path(args.logdir)
    txt_path, csv_path, txt_f, csv_f, writer = open_daily_logs(logdir, args.prefix)

    run_meta = env_fingerprint(
        extra={
            "port": args.port,
            "baud": args.baud,
            "parity": args.parity,
            "stopbits": args.stopbits,
            "bytesize": args.bytesize,
            "dst": args.dst,
            "src": args.src,
            "addr": args.addr,
            "count": args.count,
            "delay": args.delay,
            "start": args.start,
            "wrap": args.wrap,
        }
    )

    print(f"TXT log: {txt_path}")
    print(f"CSV log: {csv_path}")
    print("Run fingerprint:")
    print(json.dumps(run_meta, indent=2))

    log_txt(txt_f, "==== RUN START ====")
    log_txt(txt_f, json.dumps(run_meta, indent=2))

    # ----- CONNECT -----
    client = Df1Client(
        port=args.port,
        baudrate=args.baud,
        parity=args.parity,
        stopbits=args.stopbits,
        bytesize=args.bytesize,
        dst=args.dst,
        src=args.src,
        debug=False,  # keep clean; your internal debug can be enabled separately if needed
    )

    try:
        client.connect()

        written_val = args.start

        ok_count = 0
        bad_count = 0

        for i in range(1, args.count + 1):
            t0 = time.perf_counter()
            tns = None
            before = None
            after = None
            err = ""
            ok = False

            try:
                # READ BEFORE
                before = client.read_word(args.addr)  # expected to return int
                tns = getattr(client, "last_tns", None)  # optional if your client tracks it

                # WRITE
                to_write = written_val
                if args.wrap and args.wrap > 0:
                    to_write = to_write % args.wrap

                client.write_word(args.addr, to_write)
                tns = getattr(client, "last_tns", tns)

                # READ AFTER
                after = client.read_word(args.addr)
                tns = getattr(client, "last_tns", tns)

                ok = (after == to_write)

                if ok:
                    ok_count += 1
                else:
                    bad_count += 1
                    err = f"Mismatch: wrote {to_write}, readback {after}"
            except Exception as e:
                bad_count += 1
                err = f"{type(e).__name__}: {e}"

            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            # Console line (compact)
            status = "OK" if ok else "FAIL"
            print(
                f"[{status}] iter={i} tns={tns} before={before} wrote={written_val} after={after} "
                f"dt={elapsed_ms:.1f}ms {err}".rstrip()
            )

            # Text log (always)
            log_txt(
                txt_f,
                f"{now_iso()} [{status}] iter={i} tns={tns} before={before} wrote={written_val} after={after} "
                f"dt={elapsed_ms:.1f}ms {err}".rstrip(),
            )

            # CSV row
            writer.writerow(
                {
                    "timestamp": now_iso(),
                    "iteration": i,
                    "tns": tns,
                    "before": before,
                    "written": written_val,
                    "after": after,
                    "ok": int(ok),
                    "elapsed_ms": round(elapsed_ms, 2),
                    "error": err,
                }
            )
            csv_f.flush()

            written_val += 1
            if args.delay > 0:
                time.sleep(args.delay)

        summary = {
            "ok": ok_count,
            "fail": bad_count,
            "total": args.count,
            "pass_rate": (ok_count / args.count) if args.count else 0.0,
        }
        print("Summary:", summary)
        log_txt(txt_f, "Summary: " + json.dumps(summary))

    finally:
        try:
            client.close()
        except Exception:
            pass
        try:
            txt_f.close()
        except Exception:
            pass
        try:
            csv_f.close()
        except Exception:
            pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())