#!/usr/bin/env python3
"""Read-only scanner for the Micronova bus (Ravelli Flat 900, PL023-G01).

READ ONLY. This script can only send the read commands 0x00 (RAM) and
0x20 (EEPROM); write commands (0x80 / 0xA0) are hard-blocked.

Bus: 1200 baud, 8N2, single-wire half-duplex -> our own echo is filtered out.
Request:  [cmd, address]        cmd = 0x00 (RAM) or 0x20 (EEPROM)
Reply:    [checksum, value]     checksum = (cmd + address + value) & 0xFF

Usage:
  python3 micronova_scan.py --port /dev/ttyUSB0 --mem ram --start 0 --end 255
  python3 micronova_scan.py --mem eeprom --addr 0x7D        # single address
  python3 micronova_scan.py --mem both --csv scan.csv
"""
import argparse
import csv
import sys
import time

import serial

READ_CMDS = {"ram": 0x00, "eeprom": 0x20}
ALLOWED = frozenset(READ_CMDS.values())


def transact(ser, cmd, addr, timeout=0.3):
    if cmd not in ALLOWED:  # hard safety: never write
        raise RuntimeError(f"Command 0x{cmd:02X} is not a read command, refused")
    req = bytes([cmd, addr & 0xFF])
    ser.reset_input_buffer()
    ser.write(req)
    ser.flush()
    buf = b""
    deadline = time.monotonic() + timeout + 0.1
    while time.monotonic() < deadline and len(buf) < 4:
        buf += ser.read(4 - len(buf))
    # strip the echo of our own 2 bytes
    if buf.startswith(req):
        echo, resp = True, buf[2:]
    else:
        echo, resp = False, buf
    if len(resp) < 2:
        return None, echo, buf
    chk, val = resp[0], resp[1]
    ok = chk == (cmd + addr + val) & 0xFF
    return (val if ok else None), echo, buf


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", default="/dev/ttyUSB0")
    p.add_argument("--mem", choices=["ram", "eeprom", "both"], default="ram")
    p.add_argument("--start", type=lambda s: int(s, 0), default=0)
    p.add_argument("--end", type=lambda s: int(s, 0), default=0xFF)
    p.add_argument("--addr", type=lambda s: int(s, 0), help="read a single address")
    p.add_argument("--retries", type=int, default=3)
    p.add_argument("--delay", type=float, default=0.08, help="pause between requests (s)")
    p.add_argument("--csv", help="write results to CSV")
    a = p.parse_args()

    addrs = [a.addr] if a.addr is not None else range(a.start, a.end + 1)
    mems = ["ram", "eeprom"] if a.mem == "both" else [a.mem]

    ser = serial.Serial(a.port, 1200, bytesize=8, parity=serial.PARITY_NONE,
                        stopbits=serial.STOPBITS_TWO, timeout=0.3)
    rows, echo_seen = [], False
    try:
        for mem in mems:
            cmd = READ_CMDS[mem]
            for addr in addrs:
                val, raw = None, b""
                for _ in range(a.retries):
                    val, echo, raw = transact(ser, cmd, addr)
                    echo_seen |= echo
                    if val is not None:
                        break
                    time.sleep(a.delay)
                if val is None:
                    print(f"{mem:6} 0x{addr:02X}  ---   (raw {raw.hex(' ') or 'no reply'})")
                else:
                    print(f"{mem:6} 0x{addr:02X}  0x{val:02X}  {val:3d}")
                rows.append((mem, f"0x{addr:02X}", "" if val is None else val, raw.hex(" ")))
                time.sleep(a.delay)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
    finally:
        ser.close()
    if not echo_seen:
        print("Warning: no echo seen. Check the wiring (diode/TXD) or half-duplex merge.", file=sys.stderr)
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["mem", "addr", "value", "raw"])
            w.writerows(rows)
        print(f"Saved to {a.csv}")


if __name__ == "__main__":
    main()
