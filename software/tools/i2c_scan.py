#!/usr/bin/env python3
"""
Scan an I2C bus and name the addresses this project cares about.

    python3 tools/i2c_scan.py            # bus 1
    python3 tools/i2c_scan.py --bus 1

Expected on a healthy station:
    0x18  MCP9808  local board (the HAT on the Pi)
    0x19  MCP9808  remote sensor board, at the far end of the Cat6
    0x20  RM3100   magnetometer, on the remote board

Seeing 0x18 but not 0x19/0x20 means the Pi and HAT are fine and the problem is
in the cable, the remote board, or its power.
"""

from __future__ import annotations

import argparse
import sys

KNOWN = {
    0x18: "MCP9808 temperature - LOCAL board",
    0x19: "MCP9808 temperature - REMOTE sensor board",
    0x1A: "MCP9808 temperature - alternate address",
    0x20: "RM3100 magnetometer (SA1=0 SA0=0)",
    0x21: "RM3100 magnetometer (SA1=0 SA0=1)",
    0x22: "RM3100 magnetometer (SA1=1 SA0=0)",
    0x23: "RM3100 magnetometer (SA1=1 SA0=1)",
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bus", type=int, default=1)
    args = ap.parse_args(argv)

    try:
        from smbus2 import SMBus, i2c_msg
    except ModuleNotFoundError:
        print("smbus2 is not installed:  pip install smbus2")
        return 1

    found = []
    with SMBus(args.bus) as bus:
        for addr in range(0x03, 0x78):
            try:
                bus.i2c_rdwr(i2c_msg.read(addr, 1))
                found.append(addr)
            except OSError:
                pass

    print("i2c-" + str(args.bus) + ": " + str(len(found)) + " device(s)")
    for addr in found:
        print("  " + hex(addr) + "  " + KNOWN.get(addr, "unknown"))
    for addr, name in KNOWN.items():
        if addr in (0x18, 0x19, 0x20) and addr not in found:
            print("  MISSING " + hex(addr) + "  " + name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
