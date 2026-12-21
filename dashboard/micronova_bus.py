"""Single shared access to the Micronova bus (L023, 1200 baud 8N2, half-duplex with echo).

Every transaction (request + reply) runs under an exclusive file lock
(fcntl.flock on LOCK_PATH). Every script that uses the port must take the same
lock, so the dashboard, loggers and one-off scripts never talk over each other:

    from micronova_bus import bus_lock
    with bus_lock():
        ...  # write/read on /dev/ttyUSB0

SimBus emulates the stove (no port needed) for testing the dashboard.
"""
import contextlib
import csv
import fcntl
import os
import random
import threading
import time
from datetime import datetime

# lock file lives in the project root (one level above this directory)
LOCK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".ttyUSB0.lock")
READ = {"ram": 0x00, "eeprom": 0x20}
WRITE = {"ram": 0x80, "eeprom": 0xA0}


@contextlib.contextmanager
def bus_lock(timeout=10.0):
    """Exclusive lock across processes. Waits at most `timeout` s."""
    fd = os.open(LOCK_PATH, os.O_RDWR | os.O_CREAT, 0o664)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise TimeoutError("Bus busy: held by another process (lock)")
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)  # closing releases the lock


def other_port_users(port="/dev/ttyUSB0"):
    """PIDs + command lines of other processes that have the port open."""
    try:
        target = os.path.realpath(port)
    except OSError:
        return []
    found = []
    me = os.getpid()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        if int(pid) == me:
            continue
        try:
            for fd in os.listdir(f"/proc/{pid}/fd"):
                if os.path.realpath(f"/proc/{pid}/fd/{fd}") == target:
                    with open(f"/proc/{pid}/cmdline", "rb") as f:
                        cmd = f.read().replace(b"\0", b" ").decode(errors="replace").strip()
                    found.append((int(pid), cmd))
                    break
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            continue
    return found


class SerialBus:
    """Real bus. The port stays open; every transaction runs under bus_lock()."""

    simulated = False

    def __init__(self, port="/dev/ttyUSB0"):
        import serial
        self.port = port
        self.ser = serial.Serial(port, 1200, bytesize=8, parity=serial.PARITY_NONE,
                                 stopbits=serial.STOPBITS_TWO, timeout=0.3)
        self._tlock = threading.Lock()

    def _xfer(self, frame, want, timeout=0.4):
        with self._tlock, bus_lock():
            self.ser.reset_input_buffer()
            self.ser.write(frame)
            self.ser.flush()
            buf = b""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and len(buf) < len(frame) + want:
                buf += self.ser.read(len(frame) + want - len(buf))
            time.sleep(0.02)
            return buf

    def read(self, mem, addr, retries=3):
        cmd = READ[mem]
        req = bytes([cmd, addr & 0xFF])
        for _ in range(retries):
            buf = self._xfer(req, 2, timeout=0.35)
            resp = buf[2:] if buf.startswith(req) else buf
            if len(resp) >= 2 and resp[0] == (cmd + addr + resp[1]) & 0xFF:
                return resp[1]
            time.sleep(0.05)
        return None

    def write(self, mem, addr, val):
        cmd = WRITE[mem]
        frame = bytes([cmd, addr & 0xFF, val & 0xFF, (cmd + addr + val) & 0xFF])
        raw = self._xfer(frame, 2, timeout=0.6)
        return frame, raw

    def close(self):
        self.ser.close()


class SimBus:
    """Simulated stove based on a real scan (data/scan_2026-12-18.csv). Never touches a port."""

    simulated = True

    def __init__(self, scan_csv=None):
        self.ram = [0] * 256
        self.eeprom = [0] * 256
        if scan_csv and os.path.exists(scan_csv):
            with open(scan_csv) as f:
                for row in csv.DictReader(f):
                    if row["value"] != "":
                        arr = self.ram if row["mem"] == "ram" else self.eeprom
                        arr[int(row["addr"], 16)] = int(row["value"])
        self.ram[0x21] = 0
        self.ram[0x01] = 21
        self.ram[0x3E] = 20
        self.ram[0x0D] = 0
        self.ram[0x34] = 1
        self.eeprom[0x04] = 18
        self._since = time.monotonic()
        self._lock = threading.Lock()

    def _tick(self):
        now = time.monotonic()
        t = now - self._since
        s = self.ram[0x21]
        # sped-up state machine: each phase ~40 s
        nxt = {1: 2, 2: 3, 3: 4, 5: 4, 6: 0}
        if s in nxt and t > 40:
            s = nxt[s]
            self._since = now
        self.ram[0x21] = s
        target = {0: 20, 1: 22, 2: 25, 3: 60, 4: 140, 5: 120, 6: 70, 7: 30}.get(s, 25)
        flue = self.ram[0x3E]
        flue += max(-3, min(3, (target - flue) // 4)) + random.choice((-1, 0, 0, 1))
        self.ram[0x3E] = max(15, flue)
        if s == 4 and random.random() < 0.05:
            self.ram[0x01] = min(self.eeprom[0x7D] + 1, self.ram[0x01] + 1)
        self.ram[0x0D] = {2: self.eeprom[0x03], 3: self.eeprom[0x04],
                          4: self.eeprom[0x04 + max(1, self.ram[0x34])]}.get(s, 0)
        self.ram[0x34] = self.eeprom[0x7F] if s == 4 else 1

    def read(self, mem, addr, retries=3):
        with self._lock:
            time.sleep(0.004)
            self._tick()
            return (self.ram if mem == "ram" else self.eeprom)[addr & 0xFF]

    def write(self, mem, addr, val):
        cmd = WRITE[mem]
        frame = bytes([cmd, addr, val, (cmd + addr + val) & 0xFF])
        with self._lock:
            if mem == "ram" and addr == 0xE8 and val == 0x55:
                if self.ram[0x21] == 0:
                    self.ram[0x21] = 1
                    self._since = time.monotonic()
            elif mem == "ram" and addr == 0x21:
                self.ram[0x21] = 6 if self.ram[0x21] not in (0, 6) else 0
                self._since = time.monotonic()
            elif mem == "eeprom":
                self.eeprom[addr] = val
                if addr == 0x7F:
                    self.ram[0x19] = val
            else:
                self.ram[addr] = val
        return frame, frame + bytes([frame[3], val])

    def close(self):
        pass


def ts():
    return datetime.now().strftime("%H:%M:%S")
