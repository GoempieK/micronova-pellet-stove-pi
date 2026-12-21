#!/usr/bin/env python3
"""Sends the start command ONCE (RAM 0xE8 = 0x55).
Refuses if the status (RAM 0x21) is not 0 (off) or 6 (final cleaning / off).
"""
import sys
import time

import serial

from micronova_scan import transact

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB0"

ser = serial.Serial(PORT, 1200, bytesize=8, parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_TWO, timeout=0.3)
try:
    st = None
    for _ in range(3):
        st, _, _ = transact(ser, 0x00, 0x21)
        if st is not None:
            break
    print("status before start:", st)
    if st not in (0, 6):
        sys.exit("Refused: status is not 0 or 6, reset the alarm on the panel first.")
    addr, val = 0xE8, 0x55
    frame = bytes([0x80, addr, val, (0x80 + addr + val) & 0xFF])
    ser.reset_input_buffer()
    ser.write(frame)
    ser.flush()
    time.sleep(0.2)
    raw = ser.read(8)
    print("sent:", frame.hex(" "), " received:", raw.hex(" ") or "nothing")
    time.sleep(2)
    for _ in range(5):
        print("status after start:", transact(ser, 0x00, 0x21)[0])
        time.sleep(2)
finally:
    ser.close()
