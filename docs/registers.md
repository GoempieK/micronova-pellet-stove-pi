# Register map (Ravelli Flat 900, Micronova PL023-G01)

Found by full read-only scans, 600+ RAM sweeps logged during start-ups and burning, a few careful writes, and comparison
with other Micronova projects (see the sources at the bottom). **Confirmed** means the meaning was verified on this
stove (by a write that had the expected effect, or by values that match the panel/behaviour). **Hypothesis** means it
fits our data or comes from another project but was not proven here.

The same table is in [`dashboard/registers.py`](../dashboard/registers.py) and is shown in the dashboard's Pro view.

A complete dump (stove off) is in [`data/scan_2026-12-18.csv`](../data/scan_2026-12-18.csv) (columns: mem, addr, value, raw reply).

## Status codes (RAM 0x21)

| Value | Status |
|---|---|
| 0 | Off |
| 1 | Starting |
| 2 | Loading pellets |
| 3 | Ignition |
| 4 | Burning |
| 5 | Brazier cleaning |
| 6 | Final cleaning |
| 7 | Standby |
| 8 | Out of pellets |
| 9 | Ignition failed |
| 10 | Alarm |

## RAM

| Address | Meaning | Unit | Confidence |
|---|---|---|---|
| `0x00` | Internal counter (runs 0-255 continuously) |  | confirmed |
| `0x01` | Room temperature (7 online sources: value / 2 = °C; still to compare with the panel) | °C | confirmed |
| `0x02` | Flue gas - 30 °C (P158 project on the same L023 board: confirmed) | °C | confirmed |
| `0x04` | Copy of the power level (P158 project) |  | confirmed |
| `0x07` | Countdown minutes (together with 0x13) | min | hypothesis |
| `0x0A` | Room/convection fan level, 0 when stopped (P158 + micronova-controller) |  | confirmed |
| `0x0D` | Live auger on-time | × 0.1 s | confirmed |
| `0x13` | Countdown seconds (together with 0x07) | s | hypothesis |
| `0x19` | Power level? (stayed 3 while 0x7F changed the power) |  | hypothesis |
| `0x1F` | Bit field (P158: bit 4 clears when the set point is reached) |  | hypothesis |
| `0x20` | Bit field (P158: bit 3 = set point reached, "OK" on the display) |  | hypothesis |
| `0x21` | Status |  | confirmed |
| `0x27` | Copy of 0x02 | °C | hypothesis |
| `0x2F` | Changes during brazier cleaning (X100 project, uncertain) |  | hypothesis |
| `0x32` | Minutes left in the current phase; while burning: until the next brazier cleaning (P158 + X100 + our logs) | min | confirmed |
| `0x33` | Active alarm code, 0 = none (136 = 0x88 for out of pellets / failed ignition) |  | confirmed |
| `0x34` | Actual power level |  | confirmed |
| `0x36` | Exhaust fan requested: rpm = value x 10 + 250 (75 -> 1000 rpm) |  | confirmed |
| `0x37` | Exhaust fan measured: rpm = value x 10 + 250 |  | confirmed |
| `0x3E` | Flue gas temperature | °C | confirmed |
| `0x48` | Follows the exhaust fan (P158) |  | confirmed |
| `0x62` | Copy of 0x37 |  | hypothesis |
| `0x73` | Copy of room temperature 0x01 | °C | hypothesis |
| `0x83` | Copy of 0x04 |  | hypothesis |
| `0x85` | Flue gas temperature (second copy, ~0x3E) | °C | hypothesis |
| `0x92` | Rises slowly 36 -> 49 during the day: board temperature? | °C | hypothesis |
| `0xE8` | Command register: 0x55 = on (tested), 0xAA = off (official Wi-Fi module, not tested) |  | confirmed |
| `0xFD` | Internal phase (1 start, 2 loading, 3 flame phase, 4 burning, 26 flame failed) |  | hypothesis |

## EEPROM

| Address | Meaning | Unit | Confidence |
|---|---|---|---|
| `0x00` | Pr01 max. ignition time (time-out) | min | confirmed |
| `0x01` | Flame phase duration (status 3) | min | confirmed |
| `0x02` | Pr03 brazier cleaning interval (RAM 0x32 counts down from this) | min | confirmed |
| `0x03` | Auger time during ignition | × 0.1 s per 4 s | confirmed |
| `0x04` | Auger time during flame phase (Pr05) | × 0.1 s per 4 s | confirmed |
| `0x05` | Auger time power 1 | × 0.1 s per 4 s | confirmed |
| `0x06` | Auger time power 2 | × 0.1 s per 4 s | confirmed |
| `0x07` | Auger time power 3 | × 0.1 s per 4 s | confirmed |
| `0x08` | Auger time power 4 (0 = internal default 25) | × 0.1 s per 4 s | confirmed |
| `0x09` | Auger time power 5 (0 = internal default 30) | × 0.1 s per 4 s | confirmed |
| `0x0A` | Alarm delay (P158) | s | hypothesis |
| `0x0B` | Brazier cleaning duration (P158) | s | hypothesis |
| `0x0C` | Min. flue gas temperature, value + 30 (P158) | °C | hypothesis |
| `0x0D` | Max. flue gas temperature, value + 30 (P158) | °C | hypothesis |
| `0x0E` | Flue gas temperature at which the room fan starts, value + 30 (P158) | °C | hypothesis |
| `0x0F` | Exhaust fan during ignition, x10 + 250 rpm (= RAM 0x36 while loading) |  | confirmed |
| `0x1C` | Initial load duration x4 s? (P158) |  | hypothesis |
| `0x1D` | Reserve switch-off delay (P158) | min | hypothesis |
| `0x1E` | Max. threshold, value + 30 (P158) | °C | hypothesis |
| `0x1F` | Pre-load (P158) | s | hypothesis |
| `0x2A` | Unknown (earlier suspected auger time P1) |  | hypothesis |
| `0x2B` | Unknown (series 0x2A-0x2E) |  | hypothesis |
| `0x2C` | Unknown (series 0x2A-0x2E) |  | hypothesis |
| `0x2D` | Unknown (series 0x2A-0x2E) |  | hypothesis |
| `0x2E` | Unknown (series 0x2A-0x2E) |  | hypothesis |
| `0x51` | Timer program 1 on (x10 min; 144 = off) |  | hypothesis |
| `0x52` | Timer program 1 off (x10 min; 144 = off) |  | hypothesis |
| `0x56` | Timer program 2 on (x10 min; 144 = off) |  | hypothesis |
| `0x57` | Timer program 2 off (x10 min; 144 = off) |  | hypothesis |
| `0x5B` | Timer program 3 on (x10 min; 144 = off) |  | hypothesis |
| `0x5C` | Timer program 3 off (x10 min; 144 = off) |  | hypothesis |
| `0x60` | Timer program 4 on (x10 min; 144 = off) |  | hypothesis |
| `0x61` | Timer program 4 off (x10 min; 144 = off) |  | hypothesis |
| `0x7D` | Set temperature | °C | confirmed |
| `0x7F` | Set power level P1-P5 (works: RAM 0x34 follows) |  | confirmed |
| `0xE0` | Alarm history 1 (latest) |  | confirmed |
| `0xE1` | Alarm history 2 |  | confirmed |
| `0xE2` | Alarm history 3 |  | confirmed |
| `0xE3` | Alarm history 4 |  | confirmed |
| `0xE4` | Alarm history 5 |  | confirmed |
| `0xF8` | Clock: weekday (on this stove 1 = Sunday, 2 = Monday) |  | confirmed |
| `0xF9` | Clock: hour (BCD, read as hex) |  | confirmed |
| `0xFA` | Clock: minute (BCD, read as hex) |  | confirmed |
| `0xFB` | Clock: day (BCD, read as hex) |  | confirmed |
| `0xFC` | Clock: month (BCD, read as hex) |  | confirmed |
| `0xFD` | Clock: year (BCD, read as hex) |  | confirmed |

## Notes and lessons

- **Auger times** are in units of 0.1 s of auger on-time per 4 s cycle. Raising EEPROM `0x04` (flame phase, Pr05) from 13 to 18
  cured repeated "out of pellets" alarms right after ignition. New power-level values only take effect at the next power change.
- On this stove the power-level auger times are currently 18 / 20 / 24 / 27 / 32 (P1-P5). EEPROM `0x08`/`0x09` were 0, which
  means the board uses internal defaults (25 / 30).
- **Start**: RAM `0xE8` = `0x55` (frame `80 E8 55 BD`), only from status 0. This is also how the official Wi-Fi module does it.
  Writing RAM `0x21` = 1 to start is reported to cause trouble on other stoves when in an alarm state, so avoid it.
- **Off / alarm reset**: RAM `0x21` = 6 (frame `80 21 06 A7`). The stove then runs its final cleaning and goes to 0.
- **Clock**: EEPROM `0xF8`-`0xFD` in BCD (read the value as hex: `0x21` = 21). This stove counts weekday 1 = Sunday,
  2 = Monday, although some online sources say 1 = Monday. `tools/set_stove_clock.py` sets it from the Pi's time.
- **Alarm history** EEPROM `0xE0`-`0xE4` held `0x88` four times, the same code RAM `0x33` shows during "out of pellets".
- **Room temperature** RAM `0x01`: several online projects divide the value by 2. The dashboard shows the raw value;
  compare it with your panel to see which applies to your stove.

## Sources

- [albertorighetto/esphome-piazzetta-P158-micronova](https://github.com/albertorighetto/esphome-piazzetta-P158-micronova) (same L023 board, "P158" above)
- [eni23/micronova-controller](https://github.com/eni23/micronova-controller)
- [benbox69/novalink-firmware](https://github.com/benbox69/novalink-firmware) ("X100" above)
- [ESPHome Micronova](https://esphome.io/components/micronova/)
- [RidiculousLab](https://www.ridiculouslab.com/arguments/iot/stufa/micronova_en.php)
- [fabrizioromanelli/Pellet-Stove-Control](https://github.com/fabrizioromanelli/Pellet-Stove-Control)
- [Isno-Open/OpenXtraflame](https://github.com/Isno-Open/OpenXtraflame)
