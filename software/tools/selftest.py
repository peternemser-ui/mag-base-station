#!/usr/bin/env python3
"""
Bench bring-up check for the magnetometer station.

Walks the whole chain and prints a pass/fail line for each link, so you can tell
a cable fault from an address-jumper mistake from a dead sensor.

    python3 tools/selftest.py
    python3 tools/selftest.py --simulate     # proves the software, not the wiring
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from magstation import config as cfgmod          # noqa: E402
from magstation import gps as gpsmod             # noqa: E402
from magstation.logger import open_bus           # noqa: E402
from magstation.mcp9808 import MCP9808           # noqa: E402
from magstation.rm3100 import RM3100             # noqa: E402

PASS, FAIL, WARN = "  PASS", "  FAIL", "  WARN"
results = []


def check(label: str, ok: bool | None, detail: str = "") -> bool:
    tag = PASS if ok else (WARN if ok is None else FAIL)
    print(tag + "  " + label.ljust(34) + detail)
    results.append(ok)
    return bool(ok)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config")
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--seconds", type=int, default=10,
                    help="how long to sample for the noise estimate")
    args = ap.parse_args(argv)

    cfg = cfgmod.load(args.config)
    i2c = cfg["i2c"]
    print("magstation self test")
    print("config: " + cfg.get("_config_path", "?"))
    print("bus i2c-" + str(i2c["bus"]) + "   rm3100 " + hex(i2c["rm3100_address"])
          + "   temps " + hex(i2c["temp_local_address"]) + "/"
          + hex(i2c["temp_remote_address"]) + "\n")

    try:
        bus = open_bus(int(i2c["bus"]), args.simulate)
    except Exception as exc:
        check("open I2C bus", False, str(exc))
        return 1
    check("open I2C bus", True, "i2c-" + str(i2c["bus"]))

    mag = RM3100(bus, int(i2c["rm3100_address"]), int(i2c["cycle_count"]))
    try:
        rev = mag.revid()
        check("RM3100 responds", True, "REVID " + hex(rev))
        check("RM3100 REVID is 0x22", rev == 0x22, hex(rev))
    except OSError as exc:
        check("RM3100 responds", False, str(exc))
        print("\n  -> nothing at " + hex(mag.address) + ".  Check the Cat6 is in both")
        print("     RJ45 jacks, the HAT is fully seated, the address jumpers, and")
        print("     that 'i2cdetect -y " + str(i2c["bus"]) + "' shows the device.")
        return 1

    mag.configure()
    cc = mag.read_cycle_counts()
    want = int(i2c["cycle_count"])
    check("cycle counts written", cc == (want, want, want),
          str(cc) + "  gain " + format(mag.gain, ".1f") + " LSB/uT")

    bist = mag.self_test()
    check("built-in self test X", bist["x_ok"], "BIST " + hex(bist["raw"]))
    check("built-in self test Y", bist["y_ok"])
    check("built-in self test Z", bist["z_ok"])

    for label, addr in (("local (board)", i2c["temp_local_address"]),
                        ("remote (sensor)", i2c["temp_remote_address"])):
        dev = MCP9808(bus, int(addr))
        if dev.probe():
            check("MCP9808 " + label, True, format(dev.read_c(), ".2f") + " C at " + hex(addr))
        else:
            check("MCP9808 " + label, None, "not found at " + hex(addr) + " (optional)")

    # ------------------------------------------------------------ sample --
    print("\nsampling for " + str(args.seconds) + " s ...")
    rows = []
    t_end = time.time() + args.seconds
    errors = 0
    while time.time() < t_end:
        try:
            s = mag.poll_once()
            rows.append(s)
        except (OSError, TimeoutError):
            errors += 1
        time.sleep(0.1)

    check("sustained reads", errors == 0 and len(rows) > 5,
          str(len(rows)) + " samples, " + str(errors) + " errors")

    if rows:
        axes = cfgmod.axis_map_from(cfg)
        fs = [r.total_ut * 1000 for r in rows]
        f_mean = sum(fs) / len(fs)
        f_sd = math.sqrt(sum((v - f_mean) ** 2 for v in fs) / max(len(fs) - 1, 1))
        last = rows[-1]
        h, e, z = axes.apply(last.x_ut, last.y_ut, last.z_ut)
        print("\n  axis map " + axes.describe())
        print("  H " + format(h * 1000, "10.1f") + " nT")
        print("  E " + format(e * 1000, "10.1f") + " nT")
        print("  Z " + format(z * 1000, "10.1f") + " nT")
        print("  F " + format(f_mean, "10.1f") + " nT   sd " + format(f_sd, ".2f") + " nT")

        check("total field is plausible", 20000 < f_mean < 70000,
              format(f_mean, ".0f") + " nT (Earth's field is 25-65 uT)")
        check("noise under 10 nT rms", f_sd < 10.0, format(f_sd, ".2f") + " nT")
        if f_sd >= 10.0:
            print("       -> moving the sensor away from mains wiring, vehicles,")
            print("          rebar and the Pi itself usually fixes this")

    # --------------------------------------------------------------- gps --
    print("\nchecking GPS (" + cfg["gps"]["source"] + ") ...")
    client = gpsmod.make_client(cfg)
    client.start()
    deadline = time.time() + 15
    fix = client.fix
    while time.time() < deadline and not fix.valid:
        time.sleep(1)
        fix = client.fix
    client.stop()

    if fix.valid:
        check("GPS fix", True, format(fix.lat, ".6f") + ", " + format(fix.lon, ".6f")
              + "  " + str(fix.satellites_used) + " sv  src " + fix.source)
        if fix.clock_offset_s is not None:
            off_ms = fix.clock_offset_s * 1000
            check("system clock within 1 s of GPS", abs(off_ms) < 1000,
                  format(off_ms, ".0f") + " ms")
    else:
        check("GPS fix", None, "no fix yet (source: " + fix.source + ")")
        print("       -> cold start outdoors can take several minutes;")
        print("          indoors it may never fix")

    bus.close()
    bad = sum(1 for r in results if r is False)
    print("\n" + str(len(results)) + " checks, " + str(bad) + " failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
