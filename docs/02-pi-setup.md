# Raspberry Pi setup

Target: Raspberry Pi OS (64-bit) Bookworm on the Pi 4 from the CanaKit.

## 1. Operating system

Flash with Raspberry Pi Imager. In the imager's advanced options set the
hostname, enable SSH, and configure Wi-Fi — doing it there saves a keyboard
later.

**Set the timezone to UTC.** Not your local zone. Every timestamp this project
writes is UTC, and a station clock running local time is a source of errors
you will not notice until you try to compare data with someone else.

```bash
sudo timedatectl set-timezone UTC
timedatectl                       # confirm: "Time zone: UTC (UTC, +0000)"
```

## 2. Automated install

```bash
cd software
bash install.sh
```

That installs packages (`i2c-tools gpsd gpsd-clients chrony pps-tools
python3-venv unclutter`), enables I2C, creates a venv, installs the Python
dependencies, copies `config.example.toml` to `config.toml`, and downloads
Leaflet for the dashboard map.

The rest of this page is what the script does and what it deliberately leaves
to you.

## 3. I2C

```bash
sudo raspi-config nonint do_i2c 0
sudo adduser "$USER" i2c
ls /dev/i2c-*                 # expect /dev/i2c-1
```

For the 50 ft run, add this to `/boot/firmware/config.txt` and reboot:

```
dtparam=i2c_arm_baudrate=50000
```

The default 100 kHz works over short wire. Over 50 ft of Cat6 through the bus
extenders, 50 kHz is the setting that turns intermittent reads into reliable
ones. You are sampling at 1 Hz; the bus speed costs you nothing.

## 4. The 5" DSI display

Ribbon into the Pi's `DISPLAY` connector (not `CAMERA`), blue tab facing the
Ethernet jack, latch pressed down evenly. It is driver-free on Bookworm and
should come up at 800×480 on first boot.

If it stays dark, the three usual causes in order: the ribbon is in the camera
port, the ribbon is in backwards, or the latch is not fully seated at one end.

To force the resolution, in `/boot/firmware/cmdline.txt` append:
```
video=DSI-1:800x480@60
```

## 5. GPS: gpsd

Edit `/etc/default/gpsd`:

```
START_DAEMON="true"
USBAUTO="false"
DEVICES="/dev/ttyUSB0"
GPSD_OPTIONS="-n -s 38400"
```

`-n` makes gpsd poll the receiver even with no client attached, which is what
chrony needs. `USBAUTO="false"` plus an explicit device stops gpsd from
grabbing some other USB serial adapter.

```bash
sudo systemctl enable --now gpsd
gpsmon            # or: cgps -s
```

The FT232RL may enumerate as `/dev/ttyUSB1` if something else is plugged in
first. To pin it down, add a udev rule using the adapter's serial number:

```bash
udevadm info -a -n /dev/ttyUSB0 | grep -m1 ATTRS{serial}
# /etc/udev/rules.d/99-gps.rules
SUBSYSTEM=="tty", ATTRS{idVendor}=="0403", ATTRS{serial}=="<yours>", SYMLINK+="gps0"
```

then set `DEVICES="/dev/gps0"` and `serial_port = "/dev/gps0"` in `config.toml`.

## 6. Time: chrony

Replace the default NTP client's job with GPS discipline. In
`/etc/chrony/chrony.conf`:

```
# GPS time from gpsd's shared memory segment - coarse, tens of ms
refclock SHM 0 refid NMEA offset 0.000 precision 1e-3 poll 3 filter 8 noselect

# PPS on GPIO18 - this is the one that actually gives you microseconds
refclock PPS /dev/pps0 refid PPS lock NMEA poll 3

# keep the internet servers too: they sanity-check the GPS and cover a
# receiver that has lost the sky
pool 2.debian.pool.ntp.org iburst
makestep 1.0 3
```

`noselect` on the NMEA source plus `lock NMEA` on PPS is the standard pattern:
NMEA names the second, PPS places its edge.

Verify:
```bash
ppstest /dev/pps0         # should tick once per second
chronyc sources -v
chronyc tracking          # "System time" should settle within microseconds
```

Without PPS, drop the PPS line and remove `noselect` from the NMEA line. You
will sit within a few tens of milliseconds of UTC, which is still well inside
what 1 Hz sampling needs.

The logger records `clock_offset_s` — system clock minus GPS time — on every
sample, so the quality of your timebase is in the data, not just in your
memory of how you set it up.

## 7. Run it

```bash
cd software
venv/bin/python tools/selftest.py
venv/bin/python -m magstation.logger -v
venv/bin/python web/app.py
```

At boot:

```bash
sudo cp systemd/magstation-logger.service systemd/magstation-web.service \
        /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now magstation-logger magstation-web
journalctl -u magstation-logger -f
```

Both unit files assume `/home/pi/magstation` and user `pi`. Edit the
`WorkingDirectory`, `ExecStart`, and `User` lines if yours differ.

## 8. Kiosk mode on the touchscreen

```bash
mkdir -p ~/.config/autostart
cp systemd/magstation-kiosk.desktop ~/.config/autostart/
```

`kiosk.sh` waits for the dashboard to answer before launching Chromium, so it
survives a slow boot. It also disables screen blanking — if you would rather
save battery, drop the `xset` lines and set a DPMS timeout instead.

To rotate the display, add `transform=90` (or 180/270) to the output section
of `~/.config/wayfire.ini` under Wayland, or use `xrandr -o right` under X.

## 9. Keeping the data safe

The 1 Hz CSV is about 10 MB per day, so an SD card is fine for a year — but SD
cards fail, usually at the worst time.

```bash
rsync -av pi@magstation.local:magstation/data/ ./backup/
```

`retain_raw_days` in `config.toml` prunes 1 Hz rows from SQLite after the set
number of days. CSV files and the 1-minute averages are never pruned.
