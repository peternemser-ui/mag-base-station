# Wiring

## Overview

Three electrical paths and nothing else:

```
  RM3100 remote board ──Cat6──> local HAT ──GPIO/I2C──> Raspberry Pi 4
  BE-280 GPS ──4-wire──> FT232RL ──USB──> Raspberry Pi 4
  BE-280 PPS ──1 wire──> Pi GPIO18 (pin 12)        [optional, recommended]
```

---

## 1. Sensor link (Cat6)

Straight-through, both ends T568B. The kit's extender chips drive I2C as two
differential pairs plus current-limited DC power, which is what lets it run
50 ft without the bus collapsing.

**Use solid copper, not CCA.** Copper-clad aluminium has roughly 1.5× the
resistance and the voltage drop over 50 ft starves the remote board. The
manual specifies CAT5E or CAT6A shielded, solid copper, direct-burial rated.

Checks before you trust it:

- Both RJ45 jacks on the kit boards fully seated and soldered on all pins,
  including the shield tabs.
- `i2cdetect` sees 0x19 and 0x20 only when the cable is plugged in at both
  ends. If it sees them with the cable out, something is wrong with your
  address jumpers.
- If reads are intermittent, slow the bus down before suspecting hardware.
  In `/boot/firmware/config.txt`:
  ```
  dtparam=i2c_arm_baudrate=50000
  ```
  100 kHz is the default; 50 kHz or even 25 kHz is fine for 1 Hz sampling and
  much happier over a long cable.

### I2C addresses

| Address | Device | Where |
|---|---|---|
| 0x18 | MCP9808 temperature | local HAT, on the Pi |
| 0x19 | MCP9808 temperature | remote board, at the sensor |
| 0x20 | RM3100 magnetometer | remote board (0x21–0x23 if jumpered otherwise) |

---

## 2. GPS (Beitian / Geekstory BE-280, M10050)

Default 38400 baud, 8N1, NMEA. The 4-pin connector is:

| Pin | Signal | Goes to |
|---|---|---|
| 1 | PPS | Pi GPIO18 (header pin 12) — optional |
| 2 | GND | FT232RL GND **and** Pi GND (common ground) |
| 3 | TX (module out) | FT232RL **RX** |
| 4 | RX (module in) | FT232RL **TX** |

Verify the pin order against your own cable's colours before connecting —
module revisions differ, and a reversed VCC/GND will kill the receiver.

### Voltage

- **Set the FT232RL jumper to 3.3 V.** The BE-280's logic is 3.3 V.
- **Power the module from the Pi's 5 V pin** (header pin 2 or 4), not from the
  FT232RL's 3.3 V output. The module's spec range is 3.0–5.5 V with 5.0 V
  recommended, and the FT232RL's onboard regulator has little margin above the
  module's acquisition-time current draw.
- The module's TX idles at 3.3 V even when powered from 5 V, because of its
  internal regulator. If you want to be certain before connecting it to the
  FT232RL, power it up alone and measure TX to ground: you should see about
  3.3 V, not 5 V.

TX and RX cross over. Getting this wrong produces silence, not damage.

### Checking it

```bash
sudo systemctl stop gpsd gpsd.socket
stty -F /dev/ttyUSB0 38400 raw
cat /dev/ttyUSB0          # expect $GNRMC, $GNGGA, $GPGSV sentences
```

No fix indoors is normal. `$GNGGA` with empty position fields still means the
serial link is good — that is the thing you are testing here.

---

## 3. PPS (optional, worth doing)

NMEA over USB puts you within a few tens of milliseconds of UTC. For 1 Hz
magnetometer sampling that is already fine. PPS gets you to roughly a
microsecond, costs one wire, and makes your timestamps defensible if the data
is ever compared against other stations.

```
BE-280 PPS  ──>  Pi header pin 12 (GPIO18)
BE-280 GND  ──>  Pi header pin 6, 9, 14, 20, 25, 30, 34 or 39
```

The PPS output is 3.3 V, 100 ms high once per second — directly GPIO-safe.

**Before you connect it:** the local extender HAT sits on the same 40-pin
header. It has a long-tail header so the GPIO stays reachable on top, but
check the HAT's schematic to confirm it does not use GPIO18 for anything. If
it does, move PPS to another free GPIO and change the overlay to match.

In `/boot/firmware/config.txt`:
```
dtoverlay=pps-gpio,gpiopin=18
```

Then see [02-pi-setup.md](02-pi-setup.md) for the gpsd and chrony side.

---

## 4. Power

| Load | Typical |
|---|---|
| Pi 4 (2 GB) running the logger and dashboard | 3.5–4.5 W |
| 5" DSI touchscreen | 1.0–1.5 W |
| GPS + FT232RL + remote sensor board | < 0.5 W |
| **Total** | **~5–6 W** |

The Anker Zolo 20000 mAh is about 74 Wh of cells, call it 60 Wh after
conversion losses. That is roughly **10–12 hours** with the screen on, and
15+ hours with it blanked. For a longer run, blank the display when nobody is
looking at it:

```bash
# in the kiosk session
xset dpms 0 0 600        # screen off after 10 minutes idle
```

Do not seal the power bank inside an airtight box. The battery tray is open
and ventilated on purpose.

---

## Magnetic hygiene

The sensor can resolve under 10 nT. For scale, a steel screw at 30 cm is worth
hundreds of nT, and a car at 10 m is clearly visible in the data.

- Nylon fasteners only in the sensor pod. No steel, no heat-set brass inserts
  there, no metal-filled or carbon-filled filament.
- Keep the Pi, the power bank, and the display at the far end of the 50 ft
  cable. That separation is the entire reason the kit is built this way.
- Do not route the Cat6 alongside mains cable, and do not coil the slack into
  a tight loop near the sensor — lay the excess out in a long flat S.
- When you are logging, stay away from the pod yourself. Phone, keys, belt
  buckle, and boots with steel shanks all show up.
