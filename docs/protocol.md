# Micronova serial protocol

As used by the Micronova PL023-G01 (L023 family) in a Ravelli Flat 900. Most Micronova boards speak the same protocol.

## Physical layer

- **One data wire** (SERIAL) plus GND. Both directions share the wire (half-duplex).
- The stove pulls SERIAL up to about 5 V when idle. A sender pulls it low (open collector / diode).
- **1200 baud, 8 data bits, no parity, 2 stop bits (8N2)**, non-inverted TTL levels.
- Because transmit and receive are merged, every byte you send also comes back on RXD (**echo**). Strip it before parsing.

## Frames

| Action | Request | Reply |
|---|---|---|
| Read RAM | `0x00`, `addr` | `checksum`, `value` |
| Read EEPROM | `0x20`, `addr` | `checksum`, `value` |
| Write RAM | `0x80`, `addr`, `value`, `checksum` | `checksum`, `value` |
| Write EEPROM | `0xA0`, `addr`, `value`, `checksum` | `checksum`, `value` |

`checksum = (command + address + value) & 0xFF` for both requests and replies.

Example, reading the status (RAM `0x21`) while the stove is off:

```
TX  00 21            request
RX  00 21            our own echo
RX  21 00            checksum 0x21 = 0x00 + 0x21 + 0x00, value 0
```

Example, switching on (RAM `0xE8` = `0x55`):

```
TX  80 E8 55 BD      0x80 + 0xE8 + 0x55 = 0x1BD -> 0xBD
RX  80 E8 55 BD      echo
RX  BD 55            stove confirms
```

## Practical notes

- Leave about 50-80 ms between requests; retry a read 2-3 times when the checksum does not match.
- Only one program may talk on the bus at a time. In this project every access goes through `dashboard/micronova_bus.py`,
  which takes an exclusive `flock` on a lock file around each request/reply.
- If you never see your own echo, TX is not reaching the line: check the diode orientation (stripe/cathode to TXD).
- If you see the echo but never a reply, SERIAL and GND are probably swapped (see [hardware.md](hardware.md)).
- Read before you write. Note the old value of anything you change; the tools in this repo log it for you.
