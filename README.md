# Magnetometer base station

A portable ground magnetometer: PNI RM3100 three-axis sensor on the end of a
50 ft Cat6 run, a Raspberry Pi 4 logging it at 1 Hz against GPS-disciplined
UTC, and a 5" touchscreen showing the field, the clock, and your position on a
map that works with no network.

Built around the [TangerineSDR / HamSCI PSWS magnetometer
kit](https://tangerinesdr.com/magnetometer.html).

```
   remote sensor pod                 50 ft Cat6                base station
  ┌──────────────────┐          (I2C over differential      ┌────────────────┐
  │ RM3100  + MCP9808│══════════  pairs + power)  ══════════│ local HAT      │
  │ remote extender  │                                      │ Raspberry Pi 4 │
  │ on a printed card│                                      │ 5" DSI screen  │
  └──────────────────┘                                      │ BE-280 GPS     │
   level, N-aligned,                                        └────────────────┘
   ≥30 m from metal                                          CSV + SQLite
```

---

## What is in here

| Path | What it is |
|---|---|
| `software/magstation/` | Drivers (RM3100, MCP9808), GPS client, storage, the logger daemon |
| `software/web/` | Two 800×480 touchscreen views: the dashboard (`/`) and the chart recorder (`/recorder`) |
| `software/tools/` | `selftest.py`, `i2c_scan.py`, offline map-tile and Leaflet fetchers |
| `software/systemd/` | Units to run the logger and dashboard at boot, plus the kiosk launcher |
| `enclosures/` | Parametric OpenSCAD housings, rendered STLs, preview images |
| `docs/` | Wiring, Pi setup, deployment, and the measurement worksheet |

### The two screens

Tap **MAP** / **REC** in the header to switch.

**`/` — dashboard.** Live H/E/Z/F in nanotesla, a selectable 15 min / 1 h /
6 h / 24 h strip chart plotted as deviation from the window mean, your
position on an offline map, GPS fix quality, both temperatures, and the
system-clock-to-GPS offset.

**`/recorder` — chart recorder.** One component at a time across a rolling
60 minutes, drawn the way a paper chart recorder works: new data enters at the
right under a fixed pointer, and the graduated tape scale slides behind it
rather than the pointer moving. The scale auto-ranges to the hour's actual
variation — typically a few nT on a quiet day — so a 20 nT disturbance on a
20,000 nT field is plainly visible instead of being a flat line. Tap H/E/Z/F
to switch component; tap the trace to freeze it for reading, tap again to
resume. The footer carries span, min, max, and the ten-minute slope in nT/min.

Everything in `software/` runs today without any hardware — `--simulate` gives
you a synthetic mid-latitude field so you can build and tune the whole stack
while the GPS is in transit.

```bash
cd software
python3 -m venv venv && venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml
venv/bin/python -m magstation.logger --simulate -v     # terminal 1
venv/bin/python web/app.py                             # terminal 2  -> :8080
```

---

## What to do next

You have both boards soldered and the Pi assembled, and you are waiting on the
GPS. Everything below except step 9 can be done before it arrives.

### 1. Check your solder work before you power anything
Under the magnifier, look at the two RJ45 jacks, the 2×20 header, and the two
7-pin headers. You are looking for dull or balled joints and for bridges
between adjacent pins. Put a meter on continuity between every neighbouring
pin pair on the 2×20 header — a bridge between 3V3 and ground here will take
the Pi with it. This is ten minutes that can save the kit.

### 2. Work out what the two shorting jumpers do
The kit ships two 0.1" jumpers and the manual does not say what they select —
most likely the RM3100 address (SA0/SA1) and/or bus pull-ups. Open the KiCad
schematic from [HamSCI/PSWS-Magnetometer](https://github.com/HamSCI/PSWS-Magnetometer)
and confirm before you fit them. If they set the address, note which address
you chose and put it in `config.toml` as `rm3100_address`.

### 3. Flash and set up the Pi
Raspberry Pi OS (64-bit, Bookworm). **Set the timezone to UTC** — not your
local zone. Then enable I2C and install everything:

```bash
cd software && bash install.sh
```

Full detail, including the long-cable I2C clock setting: [docs/02-pi-setup.md](docs/02-pi-setup.md).

### 4. Fit the display, then the HAT
DSI ribbon to the Pi's `DISPLAY` port, contacts facing the right way, latch
down. Boot and confirm 800×480. Only then power down and seat the local
extender HAT on the GPIO header.

### 5. Find the boards on the bus
```bash
venv/bin/python tools/i2c_scan.py
```
With the HAT alone you should see **0x18**. Plug the Cat6 into both RJ45 jacks
and scan again: **0x19** and **0x20** should appear. If 0x18 shows up but the
remote does not, the problem is the cable, the remote board, or its power —
not the Pi. Over 50 ft, if reads are intermittent, drop the bus clock
(`dtparam=i2c_arm_baudrate=50000`).

### 6. Run the self test
```bash
venv/bin/python tools/selftest.py
```
This walks the whole chain and tells you which link failed: chip ID, cycle
counts, the RM3100's built-in self test, both temperature sensors, a sustained
read burst, an rms noise figure, and the GPS. A healthy bench result is a
total field between 25 and 65 µT and noise under about 10 nT rms.

### 7. Start logging with a fixed position
Put your site's coordinates in `config.toml` under `[gps]` with
`source = "static"`. You get real magnetometer data, real UTC, real CSV files,
and a working dashboard now — and when the GPS arrives you change one line.

### 8. Measure the boards, then print
Fill in [docs/04-measurements.md](docs/04-measurements.md) with calipers,
transfer the numbers into the parameter block at the top of each `.scad` file,
and re-render. See [enclosures/README.md](enclosures/README.md) for print
settings and the hardware list. **Nothing ferrous in the sensor pod.**

### 9. When the GPS arrives
Wire it to the FT232RL, run gpsd, point chrony at it, and optionally feed PPS
to a GPIO for microsecond time. Switch `source = "gpsd"`.
Wiring and the PPS setup: [docs/01-wiring.md](docs/01-wiring.md).

### 10. Cache the map and go out
```bash
venv/bin/python tools/fetch_tiles.py --lat <your lat> --lon <your lon> --radius-km 3
```
Then [docs/03-deployment.md](docs/03-deployment.md) for siting, levelling, the
north-alignment procedure, and checking your numbers against IGRF.

---

## What the station records

`data/raw/<SITE>_<date>.csv` at 1 Hz, and `data/minute/<SITE>_<month>_1min.csv`
with 60-second averages — the same cadence the PSWS project publishes.

| Field | Meaning |
|---|---|
| `ts_utc`, `ts_unix` | UTC timestamp of the sample, from the system clock |
| `h_nt`, `e_nt`, `z_nt` | Geomagnetic north / east / down, nanotesla |
| `f_nt` | Total field strength |
| `x_raw`, `y_raw`, `z_raw` | Raw 24-bit sensor counts, before any axis mapping |
| `temp_local_c`, `temp_remote_c` | MCP9808 at the HAT and at the sensor |
| `lat`, `lon`, `alt_m` | Position (averaged, if `freeze_position` is on) |
| `fix_mode`, `sats_used`, `hdop` | GPS fix quality |
| `clock_offset_s` | System clock minus GPS time — your timing audit trail |

Raw counts are kept deliberately. If you later discover the axis map or the
gain was wrong, you can reprocess without having lost anything.

---

## Honest limitations

- **Surface deployment costs you temperature stability.** The RM3100 and its
  electronics drift with temperature, and a pod sitting in the sun will put a
  daily cycle into your data that looks like a geomagnetic signal but is not.
  That is why the PSWS standard install buries the sensor in PVC. The pod is
  the right answer for portable work; the `pvc_sled` part is here for when you
  want a permanent site. The logged remote temperature is what lets you tell
  the two apart afterwards.
- **A 3D-printed box is weather-resistant, not waterproof.** Gasket groove,
  drains, and sheltered ports get you through rain and dew. For a station left
  out for months, move the electronics into a commercial IP65 box and keep the
  printed parts for the sensor.
- **The axis map is a starting point, not a calibration.** `H = -Z, E = Y,
  Z = X` is what the PSWS manual gives for the standard orientation. Verify it
  with the rotation procedure before you trust an absolute number.
- **The GPS fix is not a survey.** Consumer GNSS gives a few metres
  horizontally and worse vertically. `freeze_position` averages it, which
  helps, but if you need real coordinates, survey the site once.

## Sources

- [TangerineSDR magnetometer kit](https://tangerinesdr.com/magnetometer.html)
- [PSWS Ground Magnetometer Installation and Operation Manual](https://hamsci.org/mag_install)
- [HamSCI/rm3100-runMag](https://github.com/HamSCI/rm3100-runMag) — the reference C implementation; register map and defaults here were cross-checked against it
- [HamSCI/PSWS-Magnetometer](https://github.com/HamSCI/PSWS-Magnetometer) — board design files
- [Citizen science: development of a low-cost magnetometer system](https://pmc.ncbi.nlm.nih.gov/articles/PMC11417684/) — the paper behind the 400 cycle counts / 1 Hz / 60 s averaging choices
- [IGRF field calculator](https://wdc.kugi.kyoto-u.ac.jp/igrf/point/index.html) — check your total field against this
