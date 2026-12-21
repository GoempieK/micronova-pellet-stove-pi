# Hardware

## Overview

```
Raspberry Pi 5 ──USB── Waveshare isolated USB-TTL ──(RXD, TXD+diode, GND)── DB9 male ──► stove DB9 female
     (home network)          isolation barrier            3 wires                      Micronova PL023-G01
```

![Wiring](../hardware/wiring-pi-waveshare-db9.png)

## Parts

| Part | Why |
|---|---|
| Raspberry Pi 5, 4 GB (any Linux machine works) | Runs the dashboard and tools 24/7 |
| **Waveshare industrial isolated USB to RS232/485/TTL** (FT232RNL, SKU 15817) | Galvanic isolation between the Pi and the stove, and it powers its own TTL side, so the stove's supply pins stay unused. Set its TTL voltage switch to **5V**. Shows up as `/dev/ttyUSB0` |
| **DB9 male** to screw-terminal breakout (e.g. Adafruit) | No soldering. The stove has a **female** socket |
| Schottky diode **1N5819** or **BAT43** | Lets TXD pull the shared line low without fighting the stove |
| 3 short wires | RXD, TXD (via diode), GND |

## Wiring (as used on this stove)

| From | To |
|---|---|
| Adapter **RXD** | DB9 **pin 7 — SERIAL** |
| Adapter **TXD** | diode **cathode** (stripe). Diode **anode** → DB9 **pin 7 — SERIAL** |
| Adapter **GND** | DB9 **pin 8 — GND** |
| DB9 pin 3 (~17 V), pin 1 (5 V), all others | **not connected** |

## ⚠ Pin 7 and pin 8 are swapped on this stove

![DB9 pinout](../hardware/db9-pinout.png)

Almost every published Micronova L023 pinout (forum posts and ESP-based projects)
says **pin 7 = GND and pin 8 = SERIAL**. On this Ravelli Flat 900 it is the other way round:
**pin 7 = SERIAL, pin 8 = GND**. Some other stoves (for example a Klover with an L023_8 board) are also reported
to be reversed, so always check.

How to check with a multimeter:

1. Stove in standby, nothing plugged into the DB9, multimeter on DC volts.
2. Put the black probe on one of pin 7 / pin 8 and the red probe on the other. In the right orientation you read
   about **+5 V** on SERIAL (idle high). Pin 3 reads roughly 16-20 V against GND.
3. Optional continuity test, **with the stove unplugged from mains**: GND beeps through to the minus of the coin cell
   on the controller board, or to the tab of the 7805 regulator.
4. The pin numbers are moulded in tiny print next to the holes. Trust those over any drawing.

With the isolated adapter, swapping SERIAL and GND does no harm: you will see your own echo but never a reply.

## How the one-diode merge works

- TXD low → current flows from the SERIAL line through the diode into TXD → the line goes low.
- TXD high (idle) → the diode blocks; the stove's internal pull-up keeps the line at ~5 V.
- RXD is connected straight to SERIAL, so it hears both the stove and our own bytes (echo, filtered in software).

A Schottky diode is used because its low forward voltage (~0.3 V) keeps the "low" level well below the logic threshold.

## Soldered alternative: open-collector buffer

If you prefer a textbook open-collector driver: TXD → **SN74LS07N** (open collector) → 100 Ω → SERIAL;
SERIAL → 1 kΩ → RXD; 10 kΩ pull-up from SERIAL to the adapter's isolated 5 V; 100 nF decoupling on the '07;
tie unused '07 inputs to 5 V. Functionally identical to the diode version.

## Earlier approach: ESP8266 + optocouplers

This project started with a NodeMCU (ESP8266), three PC817 optocouplers and the
[philibertc/micronova_controller](https://github.com/philibertc/micronova_controller) firmware. That works too, but a
Pi with a USB adapter made it much easier to scan and log the whole memory, so this repo focuses on the Pi setup.

## Safety

- There is **230 V** on the controller board. Only touch the DB9 connector while the stove is plugged in.
- Never connect DB9 pin 3 (~17 V) to your adapter or Pi.
- Do not hang a logic analyzer that is powered by the Pi onto the stove side: its ground would bridge the isolation.
  Use a laptop running on battery.
