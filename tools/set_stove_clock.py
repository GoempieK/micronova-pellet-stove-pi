#!/usr/bin/env python3
"""Sets the stove's clock (EEPROM 0xF8-0xFD, BCD) to the Pi's local time.
Uses the same bus lock as the dashboard. --read = read only, write nothing."""
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "dashboard"))
from micronova_bus import SerialBus, ts  # noqa: E402

LOG = os.path.join(HERE, "..", "command-log.txt")
NAMES = {0xF8: "weekday", 0xF9: "hour", 0xFA: "minute", 0xFB: "day", 0xFC: "month", 0xFD: "year"}
bcd = lambda n: (n // 10) << 4 | (n % 10)  # noqa: E731


def read_clock(bus):
    return {a: bus.read("eeprom", a) for a in NAMES}


def fmt(v):
    return " ".join(f"{NAMES[a]}={'?' if v[a] is None else format(v[a], '02x')}" for a in NAMES)


def log(t):
    with open(LOG, "a") as f:
        f.write(f"{ts()} {t}\n")
    print(t)


bus = SerialBus()
try:
    before = read_clock(bus)
    print("clock now:", fmt(before), " status:", bus.read("ram", 0x21))
    if "--read" in sys.argv:
        sys.exit()
    if None in before.values():
        sys.exit("Could not read all clock addresses, stopped.")
    log(f"CLOCK before: {fmt(before)}")
    # weekday: 1 = Sunday (that is how this stove's own clock counts).
    # Wait until just after a minute change so minute and hour are consistent.
    while datetime.now().second > 3:
        time.sleep(0.5)
    n = datetime.now()
    target = {0xFD: bcd(n.year % 100), 0xFC: bcd(n.month), 0xFB: bcd(n.day),
              0xF8: n.isoweekday() % 7 + 1, 0xF9: bcd(n.hour), 0xFA: bcd(n.minute)}
    for a, v in target.items():
        if before[a] == v:
            continue
        frame, raw = bus.write("eeprom", a, v)
        log(f"SENT {frame.hex(' ')} (EEPROM 0x{a:02X} {NAMES[a]} {before[a]:02x}->{v:02x}, set clock) reply {raw.hex(' ') or 'none'}")
    time.sleep(1)
    after = read_clock(bus)
    log(f"CLOCK after: {fmt(after)} (Pi time {datetime.now():%a %d-%m-%Y %H:%M:%S})")
finally:
    bus.close()
