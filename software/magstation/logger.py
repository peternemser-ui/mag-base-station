"""
magstation logger - the acquisition daemon.

Samples the RM3100 at a fixed rate on UTC second boundaries, tags every sample
with UTC and the GPS fix, writes 1 Hz rows and 1-minute averages to SQLite +
CSV, and publishes a status snapshot the dashboard reads.

    python3 -m magstation.logger                 # normal run
    python3 -m magstation.logger --simulate      # no hardware needed
    python3 -m magstation.logger --once          # single reading, then exit
"""

from __future__ import annotations

import argparse
import json
import math
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config as cfgmod
from . import gps as gpsmod
from .mcp9808 import MCP9808
from .rm3100 import RM3100
from .storage import Storage

UT_TO_NT = 1000.0


# --------------------------------------------------------------------------
# A fake I2C bus so the whole stack - logger, database, dashboard, map - can be
# exercised before the hardware is wired up.
# --------------------------------------------------------------------------
class SimulatedBus:
    """Synthesises a plausible mid-latitude field with diurnal drift and noise."""

    def __init__(self):
        self._cc = 400
        self._t0 = time.time()

    def write_i2c_block_data(self, addr, reg, data):
        if addr == 0x20 and reg == 0x04 and len(data) >= 2:
            self._cc = (data[0] << 8) | data[1]

    def read_i2c_block_data(self, addr, reg, length):
        import random
        if addr in (0x18, 0x19):
            if reg == 0x06:
                return [0x00, 0x54]
            base = 21.0 if addr == 0x18 else 12.0
            raw = int((base + random.gauss(0, 0.05)) * 16) & 0x0FFF
            return [(raw >> 8) & 0x1F, raw & 0xFF]
        if addr == 0x20:
            if reg == 0x36:
                return [0x22]
            if reg == 0x34:
                return [0x80]
            if reg == 0x33:
                return [0xF0]
            if reg == 0x04:
                hi, lo = (self._cc >> 8) & 0xFF, self._cc & 0xFF
                return [hi, lo, hi, lo, hi, lo]
            if reg == 0x24:
                g = 0.3671 * self._cc + 1.5
                t = (time.time() - self._t0) / 3600.0
                # sensor frame, chosen so the default map gives sane H/E/Z
                x = 48.0 + 0.04 * math.sin(2 * math.pi * t / 24) + random.gauss(0, 0.002)
                y = 0.6 + 0.02 * math.sin(2 * math.pi * t / 12) + random.gauss(0, 0.002)
                z = -20.5 - 0.03 * math.sin(2 * math.pi * t / 24) + random.gauss(0, 0.002)
                out = []
                for v in (x, y, z):
                    n = int(round(v * g)) & 0xFFFFFF
                    out += [(n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF]
                return out
        raise OSError(5, "simulated: no device at " + hex(addr))

    def close(self):
        pass


def open_bus(busnum: int, simulate: bool):
    if simulate:
        return SimulatedBus()
    try:
        from smbus2 import SMBus
    except ModuleNotFoundError:
        sys.exit("smbus2 is not installed.  pip install smbus2  (or run with --simulate)")
    return SMBus(busnum)


# --------------------------------------------------------------------------
class MinuteAccumulator:
    """Running mean over a fixed wall-clock window, emitted at window close."""

    def __init__(self, seconds: int):
        self.seconds = max(1, int(seconds))
        self._bucket = None
        self._rows: list[dict] = []

    def add(self, row: dict):
        bucket = int(row["ts_unix"] // self.seconds)
        out = None
        if self._bucket is not None and bucket != self._bucket and self._rows:
            out = self._summarise(self._bucket)
            self._rows = []
        self._bucket = bucket
        self._rows.append(row)
        return out

    def _summarise(self, bucket: int) -> dict:
        rows = self._rows
        n = len(rows)

        def mean(key):
            vals = [r[key] for r in rows if r.get(key) is not None]
            return sum(vals) / len(vals) if vals else None

        f_mean = mean("f_nt")
        f_vals = [r["f_nt"] for r in rows if r.get("f_nt") is not None]
        f_sd = None
        if f_mean is not None and len(f_vals) > 1:
            f_sd = math.sqrt(sum((v - f_mean) ** 2 for v in f_vals) / (len(f_vals) - 1))

        ts = bucket * self.seconds
        return {
            "ts_unix": float(ts),
            "ts_utc": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
            "n": n,
            "h_nt": mean("h_nt"), "e_nt": mean("e_nt"), "z_nt": mean("z_nt"),
            "f_nt": f_mean, "f_sd_nt": f_sd,
            "temp_local_c": mean("temp_local_c"), "temp_remote_c": mean("temp_remote_c"),
            "lat": mean("lat"), "lon": mean("lon"), "alt_m": mean("alt_m"),
        }


class PositionAverager:
    """Keeps a running mean fix for a station that is not supposed to move."""

    def __init__(self, enabled: bool):
        self.enabled = enabled
        self.n = 0
        self.lat = self.lon = self.alt = 0.0

    def update(self, fix) -> tuple[float | None, float | None, float | None]:
        if fix.valid and fix.lat is not None and fix.lon is not None:
            if self.enabled:
                self.n += 1
                k = 1.0 / self.n
                self.lat += (fix.lat - self.lat) * k
                self.lon += (fix.lon - self.lon) * k
                if fix.alt_m is not None:
                    self.alt += (fix.alt_m - self.alt) * k
                return self.lat, self.lon, self.alt
            return fix.lat, fix.lon, fix.alt_m
        if self.enabled and self.n:
            return self.lat, self.lon, self.alt
        return None, None, None


# --------------------------------------------------------------------------
class Station:
    def __init__(self, cfg: dict, simulate: bool = False, verbose: bool = False):
        self.cfg = cfg
        self.verbose = verbose
        self.simulate = simulate
        self.axes = cfgmod.axis_map_from(cfg)

        i2c = cfg["i2c"]
        self.bus = open_bus(int(i2c["bus"]), simulate)
        self.mag = RM3100(self.bus, int(i2c["rm3100_address"]), int(i2c["cycle_count"]))
        self.t_local = MCP9808(self.bus, int(i2c["temp_local_address"]))
        self.t_remote = MCP9808(self.bus, int(i2c["temp_remote_address"]))

        self.store = Storage(cfg)
        self.status_path = Path(cfg["storage"]["data_dir"]) / "status.json"

        self.gps = gpsmod.make_client(cfg)
        self.gps.start()

        self.minutes = MinuteAccumulator(int(cfg["sampling"]["average_seconds"]))
        self.position = PositionAverager(bool(cfg["gps"].get("freeze_position", True)))

        self._running = True
        self._have_local = False
        self._have_remote = False
        self._errors = 0
        self._samples = 0
        self._last_error = None

    # ------------------------------------------------------------- setup ---
    def bring_up(self) -> None:
        rev = None
        try:
            rev = self.mag.revid()
        except OSError as exc:
            raise SystemExit(
                "No response from the RM3100 at " + hex(self.mag.address) + " on i2c-"
                + str(self.cfg["i2c"]["bus"]) + ": " + str(exc) + "\n"
                "Check: HAT seated, Cat6 plugged into both RJ45s, address jumpers, "
                "and that i2cdetect sees the device."
            )
        if rev != 0x22:
            self.log("warn", "RM3100 REVID is " + hex(rev) + ", expected 0x22")
        self.mag.configure()
        cc = self.mag.read_cycle_counts()
        self.log("info", "RM3100 ready: revid=" + hex(rev) + " cycle_counts=" + str(cc)
                 + " gain=" + format(self.mag.gain, ".1f") + " LSB/uT")

        self._have_local = self.t_local.probe()
        self._have_remote = self.t_remote.probe()
        for name, ok, dev in (("local", self._have_local, self.t_local),
                              ("remote", self._have_remote, self.t_remote)):
            if ok:
                dev.set_resolution()
            else:
                self.log("warn", "no MCP9808 " + name + " at " + hex(dev.address))
        self.log("info", "axis map: " + self.axes.describe())

    def log(self, level: str, message: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        print("[" + stamp + "] " + level.upper() + " " + message, flush=True)
        try:
            self.store.log_event(level, message)
        except Exception:
            pass

    # ------------------------------------------------------------ reading --
    def read_once(self) -> dict:
        now = datetime.now(timezone.utc)
        s = self.mag.poll_once()
        h, e, z = self.axes.apply(s.x_ut, s.y_ut, s.z_ut)
        h, e, z = h * UT_TO_NT, e * UT_TO_NT, z * UT_TO_NT
        f = math.sqrt(h * h + e * e + z * z)

        fix = self.gps.fix
        lat, lon, alt = self.position.update(fix)

        return {
            "ts_unix": now.timestamp(),
            "ts_utc": now.isoformat(timespec="milliseconds"),
            "h_nt": round(h, 2), "e_nt": round(e, 2), "z_nt": round(z, 2),
            "f_nt": round(f, 2),
            "x_raw": s.x_raw, "y_raw": s.y_raw, "z_raw": s.z_raw,
            "temp_local_c": self._temp(self.t_local, self._have_local),
            "temp_remote_c": self._temp(self.t_remote, self._have_remote),
            "lat": lat, "lon": lon, "alt_m": alt,
            "fix_mode": fix.mode, "sats_used": fix.satellites_used, "hdop": fix.hdop,
            "clock_offset_s": fix.clock_offset_s,
        }

    def _temp(self, dev: MCP9808, present: bool) -> float | None:
        if not present:
            return None
        try:
            return round(dev.read_c(), 3)
        except OSError:
            return None

    # ------------------------------------------------------------- status --
    def write_status(self, row: dict | None) -> None:
        fix = self.gps.fix
        status = {
            "site": self.cfg["site"],
            "updated": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "simulated": self.simulate,
            "samples": self._samples,
            "errors": self._errors,
            "last_error": self._last_error,
            "axis_map": self.axes.describe(),
            "cycle_count": self.cfg["i2c"]["cycle_count"],
            "gain_lsb_per_ut": round(self.mag.gain, 2),
            "sample_rate_hz": self.cfg["sampling"]["rate_hz"],
            "latest": row,
            "gps": fix.as_dict(),
            "position": {
                "lat": self.position.lat if self.position.n else fix.lat,
                "lon": self.position.lon if self.position.n else fix.lon,
                "alt_m": self.position.alt if self.position.n else fix.alt_m,
                "fixes_averaged": self.position.n,
            },
            "sensors": {
                "rm3100": True,
                "temp_local": self._have_local,
                "temp_remote": self._have_remote,
            },
        }
        # Never let a status-file hiccup (a syncing folder holding the handle,
        # a momentarily full disk) look like a sensor fault or stop the loop.
        tmp = self.status_path.with_suffix(".tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(status, fh, indent=1, default=str)
            os.replace(tmp, self.status_path)
        except OSError as exc:
            self._last_error = "status file: " + str(exc)

    # --------------------------------------------------------------- loop --
    def run(self) -> None:
        period = 1.0 / float(self.cfg["sampling"]["rate_hz"])
        self.log("info", "logging at " + format(1 / period, ".3g") + " Hz to "
                 + self.cfg["storage"]["data_dir"])
        next_t = math.ceil(time.time() / period) * period

        while self._running:
            delay = next_t - time.time()
            if delay > 0:
                time.sleep(delay)
            next_t += period

            try:
                row = self.read_once()
                self.store.add_sample(row)
                self._samples += 1
                minute = self.minutes.add(row)
                if minute:
                    self.store.add_minute(minute)
                    if self.verbose:
                        self.log("info", "1-min point " + minute["ts_utc"] + "  F="
                                 + format(minute["f_nt"] or 0, ".1f") + " nT  n="
                                 + str(minute["n"]))
                self.write_status(row)
                if self.verbose:
                    print("  " + row["ts_utc"] + "  H=" + format(row["h_nt"], "9.1f")
                          + "  E=" + format(row["e_nt"], "8.1f")
                          + "  Z=" + format(row["z_nt"], "9.1f")
                          + "  F=" + format(row["f_nt"], "9.1f") + " nT", flush=True)
            except (OSError, TimeoutError) as exc:
                self._errors += 1
                self._last_error = str(exc)
                if self._errors % 10 == 1:
                    self.log("error", "read failed (" + str(self._errors) + " total): " + str(exc))
                time.sleep(0.2)

            # drifted badly (suspend, clock step) - resynchronise to the second
            if time.time() - next_t > 5 * period:
                next_t = math.ceil(time.time() / period) * period

    def stop(self, *_):
        self._running = False

    def close(self):
        try:
            self.gps.stop()
        finally:
            self.store.close()
            self.bus.close()


# --------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="RM3100 magnetometer base station logger")
    ap.add_argument("-c", "--config", help="path to config.toml")
    ap.add_argument("--simulate", action="store_true",
                    help="run without hardware using a synthetic sensor")
    ap.add_argument("--once", action="store_true", help="take one reading and exit")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    cfg = cfgmod.load(args.config)
    print("config: " + cfg.get("_config_path", "?"))

    station = Station(cfg, simulate=args.simulate, verbose=args.verbose)
    station.bring_up()

    if args.once:
        time.sleep(1.5)  # let the GPS thread produce something
        row = station.read_once()
        station.write_status(row)
        print(json.dumps(row, indent=2, default=str))
        station.close()
        return 0

    signal.signal(signal.SIGINT, station.stop)
    signal.signal(signal.SIGTERM, station.stop)
    try:
        station.run()
    finally:
        station.log("info", "shutting down after " + str(station._samples) + " samples")
        station.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
