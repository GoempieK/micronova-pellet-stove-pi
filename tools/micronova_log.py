#!/usr/bin/env python3
"""Read-only logger: repeatedly reads the whole RAM of the Micronova bus and
writes every sweep to CSV. Uses transact() from micronova_scan.py, which
hard-blocks write commands.

  python3 micronova_log.py --minutes 25 --csv log.csv
"""
import argparse
import csv
import time
from datetime import datetime

import serial

from micronova_scan import transact

KEY = {0x21: "status", 0x01: "room", 0x3E: "flue", 0x34: "power"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", default="/dev/ttyUSB0")
    p.add_argument("--minutes", type=float, default=25)
    p.add_argument("--csv", required=True)
    a = p.parse_args()

    ser = serial.Serial(a.port, 1200, bytesize=8, parity=serial.PARITY_NONE,
                        stopbits=serial.STOPBITS_TWO, timeout=0.15)
    end = time.monotonic() + a.minutes * 60
    sweep = 0
    with open(a.csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sweep", "time"] + [f"0x{i:02X}" for i in range(256)])
        try:
            while time.monotonic() < end:
                t = datetime.now().strftime("%H:%M:%S")
                vals = []
                for addr in range(256):
                    v = None
                    for _ in range(2):
                        v, _, _ = transact(ser, 0x00, addr, timeout=0.15)
                        if v is not None:
                            break
                    vals.append("" if v is None else v)
                    time.sleep(0.01)
                w.writerow([sweep, t] + vals)
                f.flush()
                print(t, " ".join(f"{n}={vals[a_]}" for a_, n in KEY.items()), flush=True)
                sweep += 1
        finally:
            ser.close()


if __name__ == "__main__":
    main()
