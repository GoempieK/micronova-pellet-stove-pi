#!/usr/bin/env python3
"""Local dashboard for the Ravelli / Micronova pellet stove.

  python3 server.py              # SIMULATION (default, never touches the port)
  python3 server.py --real       # real stove on /dev/ttyUSB0

Then open http://<pi>:8080 . Every write goes through two steps
(prepare -> confirm) and is logged in command-log.txt.
"""
import argparse
import json
import os
import secrets
import sys
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from registers import EEPROM, RAM, STATUS  # noqa: E402
from micronova_bus import SerialBus, SimBus, other_port_users, ts  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)  # project root: logs live here
STATIC = os.path.join(HERE, "static")
SCAN_CSV = os.path.join(ROOT, "data", "scan_2026-12-18.csv")


class App:
    def __init__(self, bus, cmdlog, livelog, write_live):
        self.bus = bus
        self.cmdlog = cmdlog
        self.livelog = livelog
        self.write_live = write_live
        self.state = {}
        self.history = deque(maxlen=720)  # 1 h at 5 s
        self.ram = [None] * 256
        self.eeprom = [None] * 256
        self.scan = {"busy": False, "progress": 0, "time": None}
        self.pending = {}
        self.wlock = threading.Lock()
        self.last_live = 0
        self.error = None

    # ---------- logging ----------
    def log_cmd(self, text):
        with open(self.cmdlog, "a") as f:
            f.write(f"{ts()} {text}\n")

    # ---------- polling ----------
    POLL = (("status", 0x21), ("room", 0x01), ("flue", 0x3E), ("auger", 0x0D), ("power", 0x34))

    def poll_once(self, eeprom_too):
        b = self.bus
        vals = {k: b.read("ram", a) for k, a in self.POLL}
        for k, a in self.POLL:
            if vals[k] is not None:
                self.ram[a] = vals[k]
        v = b.read("ram", 0x19)
        if v is not None:
            self.ram[0x19] = v
            self.state["ram19"] = v
        if eeprom_too or "set_temp" not in self.state:
            for k, a in (("set_temp", 0x7D), ("power_set", 0x7F)):
                v = b.read("eeprom", a)
                if v is not None:
                    self.eeprom[a] = v
                    self.state[k] = v
        self.state.update({k: v for k, v in vals.items() if v is not None})
        self.state["status_text"] = STATUS.get(self.state.get("status"), "unknown")
        self.state["time"] = ts()
        self.state["ok"] = None not in vals.values()
        self.history.append([int(time.time()), vals["room"], vals["flue"], vals["status"]])
        if self.write_live and time.monotonic() - self.last_live >= 15:
            self.last_live = time.monotonic()
            with open(self.livelog, "a") as f:
                f.write(f"{ts()} status={vals['status']} room={vals['room']} "
                        f"flue={vals['flue']} power={vals['power']}\n")

    def poller(self, interval):
        n = 0
        while True:
            if not self.scan["busy"]:
                try:
                    self.poll_once(eeprom_too=(n % 6 == 0))
                    self.error = None
                except Exception as e:  # bus busy or disconnected
                    self.error = str(e)
                n += 1
            time.sleep(interval)

    def full_scan(self):
        if self.scan["busy"]:
            return
        self.scan.update(busy=True, progress=0)
        try:
            for i, (mem, arr) in enumerate((("ram", self.ram), ("eeprom", self.eeprom))):
                for a in range(256):
                    arr[a] = self.bus.read(mem, a)
                    self.scan["progress"] = round((i * 256 + a + 1) / 5.12)
            self.scan["time"] = datetime.now().strftime("%d-%m %H:%M:%S")
        finally:
            self.scan["busy"] = False

    # ---------- two-step writes ----------
    def prepare(self, action, value=None):
        st = self.state.get("status")
        if action == "start":
            if st != 0:
                raise ValueError(f"Can only start from 'Off' (now: {STATUS.get(st, st)}).")
            w = ("ram", 0xE8, 0x55, "start")
        elif action == "off":
            if st in (0, 6, None):
                raise ValueError("The stove is already off.")
            w = ("ram", 0x21, 0x06, "off")
        elif action == "reset":
            if st not in (8, 9, 10):
                raise ValueError("No active alarm.")
            w = ("ram", 0x21, 0x06, "alarm reset")
        elif action == "temp":
            value = int(value)
            if not 7 <= value <= 30:
                raise ValueError("Temperature must be between 7 and 30 °C.")
            w = ("eeprom", 0x7D, value, f"set temperature {self.state.get('set_temp')}->{value} °C")
        elif action == "power":
            value = int(value)
            if not 1 <= value <= 5:
                raise ValueError("Power must be 1 to 5.")
            w = ("eeprom", 0x7F, value, f"set power {self.state.get('power_set')}->{value}")
        else:
            raise ValueError("Unknown action")
        mem, addr, val, description = w
        cmd = 0x80 if mem == "ram" else 0xA0
        frame = bytes([cmd, addr, val, (cmd + addr + val) & 0xFF])
        tok = secrets.token_hex(8)  # one-time confirmation token, not a credential
        self.pending = {k: v for k, v in self.pending.items() if v["expires"] > time.time()}
        self.pending[tok] = dict(mem=mem, addr=addr, val=val, description=description,
                                 expires=time.time() + 60)
        return {"token": tok, "description": description, "frame": frame.hex(" "),
                "address": f"{mem.upper()} 0x{addr:02X} = {val}", "eeprom": mem == "eeprom"}

    def execute(self, tok):
        p = self.pending.pop(tok, None)
        if not p or p["expires"] < time.time():
            raise ValueError("Confirmation expired, please try again.")
        with self.wlock:
            mem, addr, val = p["mem"], p["addr"], p["val"]
            tag = "[SIMULATION] " if self.bus.simulated else ""
            before = self.bus.read(mem, addr) if mem == "eeprom" else self.bus.read("ram", 0x21)
            self.log_cmd(f"{tag}{'EEPROM 0x%02X before: %s' % (addr, before) if mem == 'eeprom' else 'status: %s' % before}")
            frame, raw = self.bus.write(mem, addr, val)
            self.log_cmd(f"{tag}SENT {frame.hex(' ')} ({mem.upper()} 0x{addr:02X}={val}, "
                         f"{p['description']}, via dashboard) reply {raw.hex(' ') or 'none'}")
            time.sleep(1.5)
            if mem == "eeprom":
                after = self.bus.read(mem, addr)
                self.log_cmd(f"{tag}EEPROM 0x{addr:02X} after: {after}")
                ok = after == val
            else:
                after = self.bus.read("ram", 0x21)
                self.log_cmd(f"{tag}status: {after}")
                ok = len(raw) >= 6
        self.poll_once(eeprom_too=True)
        return {"ok": ok, "reply": raw.hex(" "), "after": after}


def tail(path, n):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 200 * n))
            lines = f.read().decode(errors="replace").splitlines()
        return lines[-n:]
    except FileNotFoundError:
        return [f"({os.path.basename(path)} does not exist yet)"]


def make_handler(app, logs):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                with open(os.path.join(STATIC, "index.html"), "rb") as f:
                    return self.send(200, f.read(), "text/html; charset=utf-8")
            if u.path == "/api/state":
                return self.send(200, {**app.state, "simulated": app.bus.simulated,
                                       "error": app.error, "history": list(app.history)})
            if u.path == "/api/memory":
                def rows(arr, known):
                    return [{"address": f"0x{a:02X}", "value": arr[a],
                             "meaning": known.get(a, ("", "", False))[0],
                             "unit": known.get(a, ("", "", False))[1],
                             "confirmed": known.get(a, ("", "", False))[2]} for a in range(256)]
                return self.send(200, {"scan": app.scan, "ram": rows(app.ram, RAM),
                                       "eeprom": rows(app.eeprom, EEPROM)})
            if u.path == "/api/log":
                name = q.get("name", ["live"])[0]
                if name not in logs:
                    return self.send(404, {"error": "unknown log"})
                n = min(int(q.get("n", ["200"])[0]), 2000)
                return self.send(200, {"lines": tail(logs[name], n), "path": os.path.basename(logs[name])})
            self.send(404, {"error": "not found"})

        def do_POST(self):
            u = urlparse(self.path)
            ln = int(self.headers.get("Content-Length", 0) or 0)
            data = json.loads(self.rfile.read(ln) or b"{}")
            try:
                if u.path == "/api/prepare":
                    return self.send(200, app.prepare(data.get("action"), data.get("value")))
                if u.path == "/api/confirm":
                    return self.send(200, app.execute(data.get("token")))
                if u.path == "/api/scan":
                    threading.Thread(target=app.full_scan, daemon=True).start()
                    return self.send(200, {"ok": True})
            except (ValueError, TypeError) as e:
                return self.send(400, {"error": str(e)})
            except Exception as e:
                return self.send(500, {"error": str(e)})
            self.send(404, {"error": "not found"})

    return H


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--real", action="store_true", help="use the real stove instead of the simulation")
    p.add_argument("--port", default="/dev/ttyUSB0")
    p.add_argument("--http", type=int, default=8080)
    p.add_argument("--interval", type=float, default=5)
    p.add_argument("--no-live-log", action="store_true", help="do not write stove-live.log")
    p.add_argument("--ignore-others", action="store_true",
                   help="start even if another process has the port open")
    a = p.parse_args()

    if a.real:
        others = other_port_users(a.port)
        if others and not a.ignore_others:
            print("Refused: the port is in use by:")
            for pid, cmd in others:
                print(f"  pid {pid}: {cmd}")
            sys.exit("Stop that first (or use --ignore-others if it also uses the bus lock).")
        bus = SerialBus(a.port)
        cmdlog = os.path.join(ROOT, "command-log.txt")
        livelog = os.path.join(ROOT, "stove-live.log")
        write_live = not a.no_live_log
    else:
        bus = SimBus(SCAN_CSV)
        cmdlog = os.path.join(HERE, "sim-command-log.txt")
        livelog = os.path.join(HERE, "sim-live.log")
        write_live = True

    logs = {"live": os.path.join(ROOT, "stove-live.log"),
            "commands": os.path.join(ROOT, "command-log.txt")}
    if bus.simulated:
        logs.update({"sim-live": livelog, "sim-commands": cmdlog})

    app = App(bus, cmdlog, livelog, write_live)
    threading.Thread(target=app.poller, args=(a.interval,), daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", a.http), make_handler(app, logs))
    print(f"Dashboard ({'REAL' if a.real else 'SIMULATION'}) on http://0.0.0.0:{a.http}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        bus.close()


if __name__ == "__main__":
    main()
