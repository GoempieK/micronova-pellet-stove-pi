# Dashboard

A small local web app to watch and operate the stove from a phone. No framework, no database: Python's standard
library HTTP server plus `pyserial`, and one HTML file with inline CSS and JavaScript.

## Two views

- **Simple page** (`http://<pi>:8080`): made for people who just want warmth. A drawn stove that shows flames, smoke,
  a glow when starting or waiting, and a dark red body on a fault; the status in one sentence ("The stove is burning",
  "The pellets have run out"); **one big button** that fits the situation (Switch on / Switch off / Clear alarm);
  the room temperature; the desired temperature with − / + and Save; power P1-P5. Every action asks "Yes / No".
- **Pro** (`http://<pi>:8080/?pro`): status, room and flue gas temperature, live auger time, power, a one-hour chart,
  live logs, and a table of all 256 RAM and 256 EEPROM values with the known addresses marked *confirmed* or
  *hypothesis*. "Re-read everything" takes about a minute.

## Screenshots

| Simple page | Pro section |
|---|---|
| <img src="screenshots/simple.png" width="300"> | <img src="screenshots/pro.png" width="520"> |

![Memory table](screenshots/pro-memory.png)

## Run

```bash
sudo apt install python3-serial      # or: pip install -r requirements.txt
python3 dashboard/server.py          # simulation (default): emulated stove, never opens the serial port
python3 dashboard/server.py --real   # real stove on /dev/ttyUSB0
```

Options: `--port /dev/ttyUSB0`, `--http 8080`, `--interval 5` (poll seconds), `--no-live-log`,
`--ignore-others` (start even if another process has the port open; only safe if it uses the same lock).

The user running it must be allowed to open the serial port: `sudo usermod -aG dialout $USER` (log out and in again).

## Run as a service

`dashboard/stove-dashboard.service` is a systemd **user** unit. It assumes the repo is cloned to
`~/micronova-pellet-stove-pi`; edit `ExecStart` otherwise.

```bash
mkdir -p ~/.config/systemd/user
cp dashboard/stove-dashboard.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now stove-dashboard
sudo loginctl enable-linger $USER          # start at boot without logging in

systemctl --user status stove-dashboard    # is it running?
systemctl --user restart stove-dashboard   # after changing server.py
journalctl --user -u stove-dashboard       # messages
```

Changes to `static/index.html` show up after a page refresh, no restart needed.

## Architecture

```
browser (phone/PC) ──HTTP──> server.py ──> micronova_bus.py ──> /dev/ttyUSB0 ──> stove
  static/index.html          web server +    read/write, lock,
  (page + JavaScript)        poller          simulation
```

- **server.py**: web server on port 8080. A background thread reads status, temperatures, auger time and power every
  5 s, and the settings every 30 s. Every 15 s it appends a line to `stove-live.log` in the project root.
- **micronova_bus.py**: talks to the stove (1200 baud 8N2, half-duplex with echo, checksums). Every request takes an
  exclusive lock on `.ttyUSB0.lock` so two programs never talk on the bus at once. Also contains `SimBus`, an emulated
  stove seeded from `data/scan_2026-12-18.csv`.
- **registers.py**: known addresses and status names.
- **static/index.html**: the whole page. It polls `/api/state` every 3 s.

## HTTP API

| Method | Path | What |
|---|---|---|
| GET | `/api/state` | Current values (`status`, `status_text`, `room`, `flue`, `auger`, `power`, `set_temp`, `power_set`, …) and `history` for the chart |
| GET | `/api/memory` | All RAM and EEPROM values read so far, with meaning and confidence |
| POST | `/api/scan` | Start a full read of RAM + EEPROM in the background |
| GET | `/api/log?name=live\|commands&n=300` | Last lines of a log |
| POST | `/api/prepare` | `{"action": "start"\|"off"\|"reset"\|"temp"\|"power", "value": n}` → checks if allowed, returns a one-time token (valid 60 s) and the exact frame |
| POST | `/api/confirm` | `{"token": "…"}` → reads the old value, writes, reads back and logs everything to `command-log.txt` |

Write rules enforced by the server: start only from status 0; off only when not already off; alarm reset only in
status 8, 9 or 10; temperature 7-30 °C; power 1-5.

| Action | Write |
|---|---|
| Switch on | RAM `0xE8` = `0x55` (`80 E8 55 BD`) |
| Switch off / clear alarm | RAM `0x21` = 6 (`80 21 06 A7`) |
| Desired temperature | EEPROM `0x7D` |
| Power P1-P5 | EEPROM `0x7F` |

## Security

There is **no authentication**. Anyone who can reach port 8080 can switch the stove on or off. Keep it on your home
network and use a VPN (Tailscale, WireGuard) for remote access. Do not expose it to the internet.
