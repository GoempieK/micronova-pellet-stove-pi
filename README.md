# micronova-pellet-stove-pi

Read and control a **Ravelli Flat 900** pellet stove with a **Micronova PL023-G01** controller board
through its **DB9 serial port**, using a Raspberry Pi, an isolated USB-TTL adapter and one diode.
Includes a small, dependency-free **web dashboard** (one big button for everyday use, plus a "Pro" view
with every RAM/EEPROM value) and command-line tools to scan, log and change the stove's memory.

![Wiring](hardware/wiring-pi-waveshare-db9.png)

> [!WARNING]
> **On this stove DB9 pin 7 is SERIAL and pin 8 is GND.** Almost every published Micronova pinout
> says the opposite (pin 7 = GND, pin 8 = SERIAL). Measure your own stove before you connect anything.
> See [DB9 pinout](#db9-pinout).

## Contents

| Path | What |
|---|---|
| [`hardware/`](hardware) | Wiring diagram and DB9 pinout (SVG + PNG) |
| [`docs/hardware.md`](docs/hardware.md) | Parts list, wiring, measuring the pinout, safety |
| [`docs/protocol.md`](docs/protocol.md) | The Micronova serial protocol (1200 baud 8N2, half-duplex) |
| [`docs/registers.md`](docs/registers.md) | RAM and EEPROM addresses found on this stove (confirmed vs. hypothesis) |
| [`docs/dashboard.md`](docs/dashboard.md) | The web dashboard: install, API, systemd |
| [`dashboard/`](dashboard) | Dashboard server (Python stdlib + pyserial) and single-file web page |
| [`tools/`](tools) | Read-only scanner, RAM logger, start command, stove clock setter |
| [`data/scan_2026-12-18.csv`](data/scan_2026-12-18.csv) | Full read-only dump of RAM + EEPROM (stove off) |

## The stove

| | |
|---|---|
| Stove | Ravelli Flat 900 (pellet, room heating) |
| Controller | Micronova **PL023-G01** (L023 family; sometimes printed/sold as L023_7) |
| Serial port | DB9 female on the back of the stove (normally used by a Wi-Fi module) |
| Bus | single-wire, half-duplex, **1200 baud, 8 data bits, no parity, 2 stop bits** |

## Hardware (no soldering)

| Part | Notes |
|---|---|
| Raspberry Pi 5 (4 GB) | Any Linux box with USB works; the Pi runs 24/7 next to the stove |
| Waveshare industrial **isolated** USB to TTL (FT232RNL, SKU 15817) | Set the TTL voltage switch to **5V**. Isolation keeps the Pi galvanically separated from the stove |
| DB9 **male** to screw-terminal breakout (e.g. Adafruit) | Plugs into the stove's female socket |
| Schottky diode **1N5819** or **BAT43** | Merges TXD and RXD onto the single SERIAL wire |
| 3 short wires | |

Wiring:

| Adapter | Goes to |
|---|---|
| RXD | DB9 **pin 7 (SERIAL)** |
| TXD | diode **cathode** (striped side); diode **anode** to DB9 **pin 7 (SERIAL)** |
| GND | DB9 **pin 8 (GND)** |
| — | DB9 pin 3 (~17 V) and pin 1 (5 V): **leave unconnected** |

How it works: the stove keeps SERIAL pulled up to ~5 V. When TXD goes low the diode pulls the line
low; when TXD is high the diode blocks and the stove's pull-up restores the idle level. RXD sees
everything on the line, including our own transmitted bytes (echo), which the software discards.

More detail, a soldered open-collector alternative (SN74LS07) and safety notes: [docs/hardware.md](docs/hardware.md).

## DB9 pinout

![DB9 pinout](hardware/db9-pinout.png)

| Pin | This stove (measured) | Most online sources |
|---|---|---|
| 7 | **SERIAL** | GND |
| 8 | **GND** | SERIAL |
| 3 | ~17 V supply (for Wi-Fi modules) — never connect | same |
| 1 | 5 V — not needed | same |

How to tell them apart with a multimeter (stove in standby, plug out of the DB9):
SERIAL idles at about 5 V relative to GND, and GND beeps through to the minus of the coin cell on
the controller board (check continuity only with the stove unplugged from mains). If you swap the two
wires nothing breaks thanks to the isolated adapter, you just get no replies.

## Protocol in 30 seconds

| Action | Send | Reply |
|---|---|---|
| Read RAM | `00 <addr>` | `<checksum> <value>` |
| Read EEPROM | `20 <addr>` | `<checksum> <value>` |
| Write RAM | `80 <addr> <value> <checksum>` | `<checksum> <value>` |
| Write EEPROM | `A0 <addr> <value> <checksum>` | `<checksum> <value>` |

`checksum = (command + address + value) & 0xFF`. Full details: [docs/protocol.md](docs/protocol.md).

Useful commands on this stove:

| What | Write | Frame |
|---|---|---|
| Switch on (only from status 0 Off) | RAM `0xE8` = `0x55` | `80 E8 55 BD` |
| Switch off / reset an alarm | RAM `0x21` = `6` | `80 21 06 A7` |
| Set temperature (°C) | EEPROM `0x7D` | |
| Set power P1-P5 | EEPROM `0x7F` (RAM `0x34` follows) | |
| Clock | EEPROM `0xF8`-`0xFD` (BCD) | see `tools/set_stove_clock.py` |

Status (RAM `0x21`): 0 Off, 1 Starting, 2 Loading pellets, 3 Ignition, 4 Burning,
5 Brazier cleaning, 6 Final cleaning, 7 Standby, 8 Out of pellets, 9 Ignition failed, 10 Alarm.

## Register findings

The full map with confidence levels is in [docs/registers.md](docs/registers.md). Highlights:

- **Room temperature** RAM `0x01`, **flue gas temperature** RAM `0x3E`, **status** RAM `0x21`,
  **actual power** RAM `0x34`, **live auger on-time** RAM `0x0D` (×0.1 s per 4 s cycle).
- **Auger times** in EEPROM: `0x03` ignition, `0x04` flame phase (Pr05), `0x05`-`0x09` power 1-5.
  A value of 0 at `0x08`/`0x09` means "use the internal default" (25 / 30).
- **Exhaust fan** RAM `0x36` (requested) and `0x37` (measured): rpm = value × 10 + 250.
- **Alarm history** EEPROM `0xE0`-`0xE4`, **clock** EEPROM `0xF8`-`0xFD` (BCD; weekday 1 = Sunday on this stove).

### A real fix found with this setup

The stove kept going into "out of pellets" (status 8) right after ignition, although the hopper was
full. Logging RAM during start-up showed the flame was lit but starved: the auger ran too briefly in
the flame phase. Raising **EEPROM `0x04` (Pr05, auger time during flame phase) from 13 to 18**
(×0.1 s per 4 s) fixed it: the stove reached status 4 (burning) with ~163 °C flue gas. The power-level
auger times were then raised to 18 / 20 / 24 / 27 / 32 for P1-P5. Old values are logged before every
write, so everything can be put back.

## Dashboard

```bash
git clone https://github.com/GoempieK/micronova-pellet-stove-pi ~/micronova-pellet-stove-pi
cd ~/micronova-pellet-stove-pi
sudo apt install python3-serial          # or: pip install -r requirements.txt
python3 dashboard/server.py              # simulation, safe to try without a stove
python3 dashboard/server.py --real       # real stove on /dev/ttyUSB0
```

The dashboard has two views on the same port:

| Simple page — `http://<pi-address>:8080` | Pro section — `http://<pi-address>:8080/?pro` |
|---|---|
| <img src="docs/screenshots/simple.png" width="300" alt="Simple page"> | <img src="docs/screenshots/pro.png" width="520" alt="Pro section"> |

**Simple page**, for everyday use by anyone in the house: a drawn stove that animates with the real state
(flames and smoke when burning, a glow while starting or waiting, dark red on a fault), the status in one plain
sentence, **one big button** that fits the situation (Switch on / Switch off / Clear alarm), the room temperature,
the desired temperature with − / + and power P1-P5. Every action asks "Yes / No" first.

**Pro section** (add `?pro` to the address, then switch with the *Stove* / *Pro* tabs), for tinkering:

- status code, live auger time, room and flue gas temperature, set point and actual power;
- a chart of flue gas and room temperature since the dashboard started;
- power setting with the exact EEPROM address it writes, and a confirmation dialog that shows the raw frame;
- live logs (`stove-live.log` and `command-log.txt`, where every write is logged with the old value);
- a table of **all 256 RAM and 256 EEPROM values**, with every known address explained and marked
  *confirmed* or *hypothesis*; "Re-read everything" reads the whole memory in about a minute.

![Pro section: memory table](docs/screenshots/pro-memory.png)

*Screenshots taken in simulation mode (`python3 dashboard/server.py`), which emulates the stove from the real
scan in `data/`; the EEPROM values shown are from before the auger tuning described above.*
Running it as a service, the HTTP API and the architecture: [docs/dashboard.md](docs/dashboard.md).

> [!CAUTION]
> The dashboard has **no login**. Keep it on your home network, or reach it from outside through a
> VPN such as Tailscale or WireGuard. Never port-forward it to the internet.

## Safety and disclaimer

- The controller board carries **230 V**. Only work on the DB9 connector, never on the board while
  the stove is plugged in.
- Do **not** connect DB9 pin 3 (~17 V) to anything.
- Writing EEPROM changes how your stove burns. Read and note the old value first (the tools do this),
  change one thing at a time and stay near the stove.
- Addresses here were found on one Ravelli Flat 900. Other Micronova stoves may differ.
- This project is not affiliated with Ravelli or Micronova. Use it at your own risk.

## Credits and related projects

- [philibertc/micronova_controller](https://github.com/philibertc/micronova_controller) — ESP8266 + optocoupler interface (this project started with it)
- [albertorighetto/esphome-piazzetta-P158-micronova](https://github.com/albertorighetto/esphome-piazzetta-P158-micronova) — register map on the same L023 board
- [eni23/micronova-controller](https://github.com/eni23/micronova-controller)
- [benbox69/novalink-firmware](https://github.com/benbox69/novalink-firmware)
- [Isno-Open/OpenXtraflame](https://github.com/Isno-Open/OpenXtraflame) — on/off through RAM `0xE8`
- [ESPHome Micronova component](https://esphome.io/components/micronova/)
- [RidiculousLab: Micronova protocol](https://www.ridiculouslab.com/arguments/iot/stufa/micronova_en.php)

## License

MIT, see [LICENSE](LICENSE).
