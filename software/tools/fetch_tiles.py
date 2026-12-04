#!/usr/bin/env python3
"""
Pre-download OpenStreetMap tiles around the deployment site so the dashboard's
map works with no network in the field.

Run on the bench, with a network, before you go out:

    python3 tools/fetch_tiles.py --lat 40.7128 --lon -74.0060 --radius-km 3

Tiles land in web/static/tiles/{z}/{x}/{y}.png and are served by the dashboard.

Be a good citizen: the OSM tile servers are donated infrastructure.  Keep the
area small, keep the zoom range sane, and do not re-run this needlessly.
See https://operations.osmfoundation.org/policies/tiles/
"""

from __future__ import annotations

import argparse
import math
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TEMPLATE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
UA = "magstation-offline-cache/1.0 (personal space weather station; low volume)"
DEST = Path(__file__).resolve().parent.parent / "web" / "static" / "tiles"


def deg2num(lat: float, lon: float, zoom: int) -> tuple[int, int]:
    lat_r = math.radians(lat)
    n = 2.0 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n)
    return x, y


def bbox(lat: float, lon: float, radius_km: float):
    dlat = radius_km / 111.32
    dlon = radius_km / (111.32 * max(math.cos(math.radians(lat)), 1e-6))
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="cache OSM tiles for offline use")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--radius-km", type=float, default=2.0)
    ap.add_argument("--min-zoom", type=int, default=10)
    ap.add_argument("--max-zoom", type=int, default=17)
    ap.add_argument("--delay", type=float, default=0.25, help="seconds between requests")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    s_lat, w_lon, n_lat, e_lon = bbox(args.lat, args.lon, args.radius_km)

    jobs = []
    for z in range(args.min_zoom, args.max_zoom + 1):
        x0, y0 = deg2num(n_lat, w_lon, z)
        x1, y1 = deg2num(s_lat, e_lon, z)
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                jobs.append((z, x, y))

    print(str(len(jobs)) + " tiles, zoom " + str(args.min_zoom) + "-" + str(args.max_zoom)
          + ", " + format(args.radius_km, ".1f") + " km around "
          + format(args.lat, ".5f") + ", " + format(args.lon, ".5f"))
    print("estimated download " + format(len(jobs) * 18 / 1024.0, ".1f") + " MB, "
          + format(len(jobs) * args.delay / 60.0, ".1f") + " min")
    if args.dry_run:
        return 0
    if len(jobs) > 8000:
        print("that is a lot of tiles - reduce radius or max-zoom")
        return 1

    got = skipped = failed = 0
    for i, (z, x, y) in enumerate(jobs, 1):
        out = DEST / str(z) / str(x) / (str(y) + ".png")
        if out.exists() and out.stat().st_size > 0:
            skipped += 1
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        url = TEMPLATE.format(z=z, x=x, y=y)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                out.write_bytes(resp.read())
            got += 1
        except urllib.error.HTTPError as exc:
            failed += 1
            if exc.code in (403, 429):
                print("\nserver said " + str(exc.code) + " - backing off, stopping here")
                break
        except Exception:
            failed += 1
        if i % 25 == 0:
            sys.stdout.write("\r  " + str(i) + "/" + str(len(jobs))
                             + "  got " + str(got) + "  cached " + str(skipped)
                             + "  failed " + str(failed))
            sys.stdout.flush()
        time.sleep(args.delay)

    print("\ndone: " + str(got) + " downloaded, " + str(skipped) + " already cached, "
          + str(failed) + " failed")
    print("tiles in " + str(DEST))
    return 0


if __name__ == "__main__":
    sys.exit(main())
