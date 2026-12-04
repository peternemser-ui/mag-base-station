"""
GPS position + UTC, from either gpsd or a raw NMEA serial stream.

Hardware in this build: Beitian/Geekstory BE-280 (u-blox-class M10050), 38400 8N1,
NMEA on TTL, fed to the Pi through an FT232RL USB-serial adapter (/dev/ttyUSB0).
The BE-280 4-pin cable also carries PPS, which is worth wiring to a Pi GPIO if
you want microsecond-class time instead of NMEA's tens of milliseconds.

Two backends:
  GpsdClient   - talks the gpsd JSON protocol on localhost:2947.  Preferred:
                 gpsd also feeds chrony, so one daemon owns the receiver.
  NmeaClient   - reads the serial port directly.  Use for bench bring-up, or if
                 you would rather not run gpsd.

Both run a background thread and expose the same .fix snapshot.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone


@dataclass
class GpsFix:
    valid: bool = False
    mode: int = 0                    # 0 unknown, 1 no fix, 2 = 2D, 3 = 3D
    lat: float | None = None
    lon: float | None = None
    alt_m: float | None = None       # height above MSL
    satellites_used: int = 0
    satellites_seen: int = 0
    hdop: float | None = None
    epx_m: float | None = None       # longitude error estimate
    epy_m: float | None = None       # latitude error estimate
    speed_ms: float | None = None
    gps_utc: str | None = None       # UTC reported by the receiver, ISO-8601
    clock_offset_s: float | None = None  # system clock minus GPS time
    updated: str | None = None       # when we last heard anything at all
    source: str = "none"

    def as_dict(self) -> dict:
        return asdict(self)


class _BaseClient(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self._lock = threading.Lock()
        self._fix = GpsFix()
        self._stop = threading.Event()

    @property
    def fix(self) -> GpsFix:
        with self._lock:
            return GpsFix(**asdict(self._fix))

    def _update(self, **kw) -> None:
        with self._lock:
            for k, v in kw.items():
                setattr(self._fix, k, v)
            self._fix.updated = datetime.now(timezone.utc).isoformat(timespec="milliseconds")

    def stop(self) -> None:
        self._stop.set()


class GpsdClient(_BaseClient):
    """Minimal gpsd JSON client - stdlib only, no python-gps package needed."""

    def __init__(self, host: str = "127.0.0.1", port: int = 2947):
        super().__init__()
        self.host, self.port = host, port

    def run(self) -> None:
        watch = b'?WATCH={"enable":true,"json":true};\n'
        while not self._stop.is_set():
            try:
                with socket.create_connection((self.host, self.port), timeout=5) as s:
                    s.sendall(watch)
                    s.settimeout(10)
                    buf = b""
                    while not self._stop.is_set():
                        chunk = s.recv(4096)
                        if not chunk:
                            break
                        buf += chunk
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            self._handle(line)
            except (OSError, socket.timeout):
                self._update(valid=False, source="gpsd (unreachable)")
                time.sleep(5)

    def _handle(self, line: bytes) -> None:
        try:
            msg = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            return
        cls = msg.get("class")
        if cls == "TPV":
            mode = int(msg.get("mode", 0))
            gps_utc = msg.get("time")
            offset = None
            if gps_utc:
                try:
                    t = datetime.fromisoformat(gps_utc.replace("Z", "+00:00"))
                    offset = (datetime.now(timezone.utc) - t).total_seconds()
                except ValueError:
                    pass
            self._update(
                valid=mode >= 2,
                mode=mode,
                lat=msg.get("lat"),
                lon=msg.get("lon"),
                alt_m=msg.get("altMSL", msg.get("alt")),
                speed_ms=msg.get("speed"),
                epx_m=msg.get("epx"),
                epy_m=msg.get("epy"),
                gps_utc=gps_utc,
                clock_offset_s=offset,
                source="gpsd",
            )
        elif cls == "SKY":
            sats = msg.get("satellites", []) or []
            self._update(
                satellites_seen=len(sats),
                satellites_used=sum(1 for s in sats if s.get("used")),
                hdop=msg.get("hdop"),
            )


def _nmea_checksum_ok(sentence: str) -> bool:
    if "*" not in sentence:
        return False
    body, _, csum = sentence[1:].partition("*")
    try:
        want = int(csum[:2], 16)
    except ValueError:
        return False
    got = 0
    for ch in body:
        got ^= ord(ch)
    return got == want


def _dm_to_deg(value: str, hemi: str) -> float | None:
    """NMEA ddmm.mmmm -> signed decimal degrees."""
    if not value or not hemi:
        return None
    try:
        dot = value.index(".")
    except ValueError:
        return None
    deg = float(value[: dot - 2])
    minutes = float(value[dot - 2:])
    dec = deg + minutes / 60.0
    return -dec if hemi in ("S", "W") else dec


class NmeaClient(_BaseClient):
    """Direct serial NMEA reader (GGA + RMC + GSV).  Requires pyserial."""

    def __init__(self, port: str = "/dev/ttyUSB0", baud: int = 38400):
        super().__init__()
        self.port, self.baud = port, baud
        self._date = None  # ddmmyy from RMC, needed to build a full timestamp

    def run(self) -> None:
        import serial  # imported lazily so gpsd-only installs need no pyserial

        while not self._stop.is_set():
            try:
                with serial.Serial(self.port, self.baud, timeout=2) as ser:
                    while not self._stop.is_set():
                        raw = ser.readline().decode("ascii", "replace").strip()
                        if raw.startswith("$") and _nmea_checksum_ok(raw):
                            self._handle(raw)
            except Exception:
                self._update(valid=False, source="nmea " + self.port + " (unreachable)")
                time.sleep(5)

    def _handle(self, sentence: str) -> None:
        f = sentence.split("*")[0].split(",")
        talker = f[0][3:]

        if talker == "GGA" and len(f) >= 15:
            quality = int(f[6] or 0)
            stamp = self._timestamp(f[1])
            self._update(
                valid=quality > 0,
                mode=3 if (quality > 0 and f[9]) else (2 if quality > 0 else 1),
                lat=_dm_to_deg(f[2], f[3]),
                lon=_dm_to_deg(f[4], f[5]),
                alt_m=float(f[9]) if f[9] else None,
                satellites_used=int(f[7] or 0),
                hdop=float(f[8]) if f[8] else None,
                gps_utc=stamp,
                clock_offset_s=self._offset(stamp),
                source="nmea " + self.port,
            )
        elif talker == "RMC" and len(f) >= 10:
            if f[9]:
                self._date = f[9]
        elif talker == "GSV" and len(f) >= 4:
            try:
                self._update(satellites_seen=int(f[3] or 0))
            except ValueError:
                pass

    def _timestamp(self, hhmmss: str) -> str | None:
        if not hhmmss or not self._date or len(self._date) != 6:
            return None
        try:
            dd, mm, yy = self._date[0:2], self._date[2:4], self._date[4:6]
            hh, mi = hhmmss[0:2], hhmmss[2:4]
            ss = float(hhmmss[4:])
            dt = datetime(
                2000 + int(yy), int(mm), int(dd), int(hh), int(mi),
                int(ss), int((ss % 1) * 1e6), tzinfo=timezone.utc,
            )
            return dt.isoformat(timespec="milliseconds")
        except ValueError:
            return None

    def _offset(self, iso: str | None) -> float | None:
        if not iso:
            return None
        try:
            t = datetime.fromisoformat(iso)
        except ValueError:
            return None
        return (datetime.now(timezone.utc) - t).total_seconds()


class StaticPosition(_BaseClient):
    """
    Stand-in for a receiver you do not have yet.

    Lets you run the whole station - logging, averaging, dashboard, map - using a
    surveyed or looked-up position, and swap in the real GPS later by changing
    one line of config.
    """

    def __init__(self, lat: float, lon: float, alt_m: float = 0.0):
        super().__init__()
        self._seed = (lat, lon, alt_m)

    def run(self) -> None:
        lat, lon, alt = self._seed
        while not self._stop.is_set():
            self._update(valid=True, mode=3, lat=lat, lon=lon, alt_m=alt,
                         satellites_used=0, source="static (configured position)")
            time.sleep(5)


def make_client(cfg: dict) -> _BaseClient:
    """Build the GPS client named by config['gps']['source']."""
    g = cfg.get("gps", {})
    source = g.get("source", "gpsd")
    if source == "gpsd":
        return GpsdClient(g.get("gpsd_host", "127.0.0.1"), int(g.get("gpsd_port", 2947)))
    if source == "nmea":
        return NmeaClient(g.get("serial_port", "/dev/ttyUSB0"), int(g.get("baud", 38400)))
    if source == "static":
        return StaticPosition(float(g["lat"]), float(g["lon"]), float(g.get("alt_m", 0.0)))
    raise ValueError("unknown gps source: " + repr(source))
