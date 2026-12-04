#!/usr/bin/env python3
"""
Download Leaflet into web/static/vendor so the dashboard works with no internet.

Run this once, on the bench, while the Pi still has a network connection.

    python3 tools/fetch_vendor.py
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

VERSION = "1.9.4"
BASE = "https://unpkg.com/leaflet@" + VERSION + "/dist/"
FILES = [
    ("leaflet.js", BASE + "leaflet.js"),
    ("leaflet.css", BASE + "leaflet.css"),
    ("images/marker-icon.png", BASE + "images/marker-icon.png"),
    ("images/marker-icon-2x.png", BASE + "images/marker-icon-2x.png"),
    ("images/marker-shadow.png", BASE + "images/marker-shadow.png"),
    ("images/layers.png", BASE + "images/layers.png"),
    ("images/layers-2x.png", BASE + "images/layers-2x.png"),
]

DEST = Path(__file__).resolve().parent.parent / "web" / "static" / "vendor"


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    failures = 0
    for name, url in FILES:
        out = DEST / name
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and out.stat().st_size > 0:
            print("have  " + name)
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "magstation/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                out.write_bytes(resp.read())
            print("got   " + name + "  (" + str(out.stat().st_size) + " bytes)")
        except Exception as exc:
            print("FAIL  " + name + ": " + str(exc))
            failures += 1
    if failures:
        print("\n" + str(failures) + " file(s) failed.  The dashboard still runs, but the")
        print("map will be blank until leaflet.js and leaflet.css are present in")
        print(str(DEST))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
