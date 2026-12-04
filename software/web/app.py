"""
magstation dashboard - a small Flask app sized for the 5" 800x480 touchscreen.

Serves:
    /                     the dashboard (readout + strip chart + map)
    /api/status           live status snapshot written by the logger
    /api/series           time series for the chart
    /api/minutes          1-minute averaged series
    /tiles/<z>/<x>/<y>    map tiles from the local offline cache

Runs read-only against the logger's SQLite file, so a crash here can never
cost you data.

    python3 web/app.py --config config.toml
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flask import Flask, abort, jsonify, render_template, request, send_file, send_from_directory  # noqa: E402

from magstation import config as cfgmod  # noqa: E402
from magstation import storage  # noqa: E402

app = Flask(__name__)
CFG: dict = {}


def _solid_png(size: int = 256, rgb: tuple[int, int, int] = (30, 34, 40)) -> bytes:
    """Build a valid solid-colour PNG, used when a map tile is not cached."""
    import struct
    import zlib

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit truecolour
    row = b"\x00" + bytes(rgb) * size
    idat = zlib.compress(row * size, 9)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


BLANK_TILE = _solid_png()


def db() -> sqlite3.Connection:
    path = CFG["storage"]["sqlite_file"]
    if not Path(path).exists():
        abort(503, "no database yet - start the logger first")
    return storage.open_readonly(path)


@app.route("/")
def index():
    return render_template(
        "index.html",
        site=CFG["site"],
        default_zoom=CFG["web"].get("default_zoom", 15),
        has_tiles=Path(CFG["web"]["tiles_dir"]).is_dir(),
    )


@app.route("/recorder")
def recorder():
    """Chart-recorder view: a scrolling hour with a sliding tape scale."""
    return render_template("recorder.html", site=CFG["site"])


@app.route("/api/status")
def api_status():
    path = Path(CFG["storage"]["data_dir"]) / "status.json"
    if not path.exists():
        return jsonify({"error": "logger has not written a status file yet",
                        "stale": True}), 200
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return jsonify({"error": "status file unreadable", "stale": True}), 200
    try:
        age = (datetime.now(timezone.utc)
               - datetime.fromisoformat(data["updated"])).total_seconds()
    except (KeyError, ValueError):
        age = None
    data["age_s"] = age
    data["stale"] = age is None or age > 10
    return jsonify(data)


def _series(table: str, minutes: int, limit: int):
    since = datetime.now(timezone.utc).timestamp() - minutes * 60
    cols = "ts_unix, h_nt, e_nt, z_nt, f_nt, temp_local_c, temp_remote_c"
    conn = db()
    try:
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM " + table + " WHERE ts_unix >= ?", (since,)
        ).fetchone()["c"]
        step = max(1, total // limit)
        rows = conn.execute(
            "SELECT " + cols + " FROM (SELECT " + cols + ", ROW_NUMBER() OVER "
            "(ORDER BY ts_unix) AS rn FROM " + table + " WHERE ts_unix >= ?) "
            "WHERE rn % ? = 0 ORDER BY ts_unix", (since, step)
        ).fetchall()
    finally:
        conn.close()
    return {
        "table": table,
        "minutes": minutes,
        "count": len(rows),
        "decimation": step,
        "t": [r["ts_unix"] for r in rows],
        "h": [r["h_nt"] for r in rows],
        "e": [r["e_nt"] for r in rows],
        "z": [r["z_nt"] for r in rows],
        "f": [r["f_nt"] for r in rows],
        "temp_local": [r["temp_local_c"] for r in rows],
        "temp_remote": [r["temp_remote_c"] for r in rows],
    }


@app.route("/api/series")
def api_series():
    minutes = max(1, min(int(request.args.get("minutes", 30)), 60 * 24 * 7))
    limit = max(50, min(int(request.args.get("points", 600)), 5000))
    table = "samples" if minutes <= 180 else "minutes"
    return jsonify(_series(table, minutes, limit))


@app.route("/api/minutes")
def api_minutes():
    minutes = max(1, min(int(request.args.get("minutes", 1440)), 60 * 24 * 90))
    limit = max(50, min(int(request.args.get("points", 1000)), 5000))
    return jsonify(_series("minutes", minutes, limit))


@app.route("/api/events")
def api_events():
    conn = db()
    try:
        rows = conn.execute(
            "SELECT ts_utc, level, message FROM events ORDER BY ts_unix DESC LIMIT 50"
        ).fetchall()
    finally:
        conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/tiles/<int:z>/<int:x>/<int:y>.png")
def tile(z: int, x: int, y: int):
    base = Path(CFG["web"]["tiles_dir"])
    path = base / str(z) / str(x) / (str(y) + ".png")
    if path.is_file():
        return send_from_directory(path.parent, path.name, max_age=86400 * 30)
    import io
    return send_file(io.BytesIO(BLANK_TILE), mimetype="image/png")


@app.route("/static/vendor/<path:name>")
def vendor(name: str):
    return send_from_directory(Path(__file__).parent / "static" / "vendor", name,
                               max_age=86400)


def main(argv=None) -> int:
    global CFG
    ap = argparse.ArgumentParser(description="magstation dashboard")
    ap.add_argument("-c", "--config")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args(argv)

    CFG = cfgmod.load(args.config)
    host = args.host or CFG["web"]["host"]
    port = args.port or int(CFG["web"]["port"])
    print("magstation dashboard on http://" + host + ":" + str(port))
    print("tiles: " + CFG["web"]["tiles_dir"])
    app.run(host=host, port=port, debug=args.debug, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
