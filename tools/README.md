# Tools

Run from this directory. All use `/dev/ttyUSB0` at 1200 baud 8N2.

| Script | What | Writes? |
|---|---|---|
| `micronova_scan.py` | Read any range of RAM and/or EEPROM, optionally to CSV | **Never** (write commands are hard-blocked) |
| `micronova_log.py` | Read all 256 RAM addresses over and over and log every sweep to CSV (great for finding what changes during start-up) | Never |
| `micronova_start.py [port]` | Send the start command once (RAM `0xE8` = `0x55`), refuses unless status is 0 or 6 | Yes |
| `set_stove_clock.py` | Set the stove clock (EEPROM `0xF8`-`0xFD`) to the Pi's time; `--read` only reads | Yes |

```bash
python3 micronova_scan.py --mem both --csv scan.csv
python3 micronova_scan.py --mem eeprom --addr 0x7D
python3 micronova_log.py --minutes 25 --csv startup.csv
python3 set_stove_clock.py --read
```

`micronova_scan.py`, `micronova_log.py` and `micronova_start.py` open the port directly and do **not** take the bus
lock: stop the dashboard first (`systemctl --user stop stove-dashboard`). `set_stove_clock.py` uses the shared lock and
can run next to the dashboard.
