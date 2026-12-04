"""Configuration loading and the sensor-frame to HEZ transform."""

from __future__ import annotations

import os
from pathlib import Path

try:
    import tomllib  # Python 3.11+ (Raspberry Pi OS Bookworm ships 3.11)
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

DEFAULTS = {
    "site": {
        "id": "MAG1",
        "name": "Portable magnetometer base station",
        "operator": "",
        "declination_deg": 0.0,
    },
    "i2c": {
        "bus": 1,
        "rm3100_address": 0x20,
        "temp_local_address": 0x18,
        "temp_remote_address": 0x19,
        "cycle_count": 400,
    },
    "sampling": {
        "rate_hz": 1.0,
        "average_seconds": 60,
        # Sensor axis -> HEZ.  The PSWS install manual gives H = -Z, E = Y, Z = X
        # for the standard remote board orientation.  Verify in the field with
        # the rotate-for-maximum-H procedure and change these if needed.
        "h_from": "-z",
        "e_from": "+y",
        "z_from": "+x",
    },
    "gps": {
        "source": "gpsd",          # gpsd | nmea | static
        "gpsd_host": "127.0.0.1",
        "gpsd_port": 2947,
        "serial_port": "/dev/ttyUSB0",
        "baud": 38400,
        "lat": 0.0,
        "lon": 0.0,
        "alt_m": 0.0,
        "freeze_position": True,   # a fixed station: average the fix, do not chase it
    },
    "storage": {
        "data_dir": "data",
        "write_csv": True,
        "sqlite_file": "data/magstation.sqlite",
        "retain_raw_days": 400,
    },
    "web": {
        "host": "0.0.0.0",
        "port": 8080,
        "tiles_dir": "web/static/tiles",
        "default_zoom": 15,
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path: str | os.PathLike | None = None) -> dict:
    """
    Load config.toml, falling back to built-in defaults for anything missing.

    Search order: explicit path, $MAGSTATION_CONFIG, ./config.toml,
    <package parent>/config.toml.
    """
    candidates = []
    if path:
        candidates.append(Path(path))
    if os.environ.get("MAGSTATION_CONFIG"):
        candidates.append(Path(os.environ["MAGSTATION_CONFIG"]))
    candidates.append(Path.cwd() / "config.toml")
    candidates.append(Path(__file__).resolve().parent.parent / "config.toml")

    cfg = DEFAULTS
    for c in candidates:
        if c.is_file():
            with open(c, "rb") as fh:
                cfg = _merge(DEFAULTS, tomllib.load(fh))
            cfg["_config_path"] = str(c)
            break
    else:
        cfg = dict(DEFAULTS)
        cfg["_config_path"] = "(built-in defaults)"

    root = Path(__file__).resolve().parent.parent
    for key in ("data_dir", "sqlite_file"):
        p = Path(cfg["storage"][key])
        if not p.is_absolute():
            cfg["storage"][key] = str((root / p).resolve())
    p = Path(cfg["web"]["tiles_dir"])
    if not p.is_absolute():
        cfg["web"]["tiles_dir"] = str((root / p).resolve())
    return cfg


class AxisMap:
    """
    Turns sensor-frame X/Y/Z into geomagnetic H (north) / E (east) / Z (down).

    Each component is specified as a signed sensor axis, e.g. "-z" or "+y".
    """

    def __init__(self, h_from: str, e_from: str, z_from: str):
        self._h = self._parse(h_from)
        self._e = self._parse(e_from)
        self._z = self._parse(z_from)

    @staticmethod
    def _parse(spec: str):
        spec = spec.strip().lower()
        sign = -1.0 if spec.startswith("-") else 1.0
        axis = spec.lstrip("+-")
        if axis not in ("x", "y", "z"):
            raise ValueError("axis spec must be one of +x -x +y -y +z -z, got " + repr(spec))
        return sign, axis

    def apply(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        src = {"x": x, "y": y, "z": z}
        return (
            self._h[0] * src[self._h[1]],
            self._e[0] * src[self._e[1]],
            self._z[0] * src[self._z[1]],
        )

    def describe(self) -> str:
        def fmt(pair):
            sign, axis = pair
            return ("-" if sign < 0 else "+") + axis.upper()
        return "H=" + fmt(self._h) + "  E=" + fmt(self._e) + "  Z=" + fmt(self._z)


def axis_map_from(cfg: dict) -> AxisMap:
    s = cfg["sampling"]
    return AxisMap(s["h_from"], s["e_from"], s["z_from"])
