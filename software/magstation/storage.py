"""
Persistence: SQLite for the dashboard to query, CSV for archival and for
anyone who wants to open the data in a spreadsheet or pandas.

SQLite runs in WAL mode so the web process can read while the logger writes.
"""

from __future__ import annotations

import csv
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    ts_unix          REAL PRIMARY KEY,
    ts_utc           TEXT NOT NULL,
    h_nt             REAL, e_nt REAL, z_nt REAL, f_nt REAL,
    x_raw            INTEGER, y_raw INTEGER, z_raw INTEGER,
    temp_local_c     REAL, temp_remote_c REAL,
    lat              REAL, lon REAL, alt_m REAL,
    fix_mode         INTEGER, sats_used INTEGER, hdop REAL,
    clock_offset_s   REAL
);
CREATE INDEX IF NOT EXISTS samples_ts ON samples(ts_unix);

CREATE TABLE IF NOT EXISTS minutes (
    ts_unix          REAL PRIMARY KEY,
    ts_utc           TEXT NOT NULL,
    n                INTEGER,
    h_nt             REAL, e_nt REAL, z_nt REAL, f_nt REAL,
    f_sd_nt          REAL,
    temp_local_c     REAL, temp_remote_c REAL,
    lat              REAL, lon REAL, alt_m REAL
);
CREATE INDEX IF NOT EXISTS minutes_ts ON minutes(ts_unix);

CREATE TABLE IF NOT EXISTS events (
    ts_unix          REAL,
    ts_utc           TEXT,
    level            TEXT,
    message          TEXT
);
"""

RAW_COLUMNS = [
    "ts_utc", "ts_unix", "h_nt", "e_nt", "z_nt", "f_nt",
    "x_raw", "y_raw", "z_raw", "temp_local_c", "temp_remote_c",
    "lat", "lon", "alt_m", "fix_mode", "sats_used", "hdop", "clock_offset_s",
]

MIN_COLUMNS = [
    "ts_utc", "ts_unix", "n", "h_nt", "e_nt", "z_nt", "f_nt", "f_sd_nt",
    "temp_local_c", "temp_remote_c", "lat", "lon", "alt_m",
]


class Storage:
    def __init__(self, cfg: dict):
        st = cfg["storage"]
        self.site = cfg["site"]["id"]
        self.data_dir = Path(st["data_dir"])
        self.write_csv = bool(st.get("write_csv", True))
        self.raw_dir = self.data_dir / "raw"
        self.min_dir = self.data_dir / "minute"
        for d in (self.data_dir, self.raw_dir, self.min_dir):
            d.mkdir(parents=True, exist_ok=True)

        Path(st["sqlite_file"]).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(st["sqlite_file"], check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)
        self.db.commit()
        self._lock = threading.Lock()

        self._raw_day = None
        self._raw_fh = None
        self._raw_w = None
        self._min_month = None
        self._min_fh = None
        self._min_w = None

    # --------------------------------------------------------------- CSV ----
    def _csv_for(self, kind: str, when: datetime):
        if kind == "raw":
            day = when.strftime("%Y-%m-%d")
            if day != self._raw_day:
                if self._raw_fh:
                    self._raw_fh.close()
                path = self.raw_dir / (self.site + "_" + day + ".csv")
                new = not path.exists()
                self._raw_fh = open(path, "a", newline="", encoding="utf-8")
                self._raw_w = csv.DictWriter(self._raw_fh, fieldnames=RAW_COLUMNS,
                                             extrasaction="ignore")
                if new:
                    self._raw_w.writeheader()
                self._raw_day = day
            return self._raw_w, self._raw_fh
        month = when.strftime("%Y-%m")
        if month != self._min_month:
            if self._min_fh:
                self._min_fh.close()
            path = self.min_dir / (self.site + "_" + month + "_1min.csv")
            new = not path.exists()
            self._min_fh = open(path, "a", newline="", encoding="utf-8")
            self._min_w = csv.DictWriter(self._min_fh, fieldnames=MIN_COLUMNS,
                                         extrasaction="ignore")
            if new:
                self._min_w.writeheader()
            self._min_month = month
        return self._min_w, self._min_fh

    # ------------------------------------------------------------- writes ---
    def add_sample(self, row: dict) -> None:
        with self._lock:
            cols = ",".join(RAW_COLUMNS)
            marks = ",".join("?" * len(RAW_COLUMNS))
            self.db.execute(
                "INSERT OR REPLACE INTO samples (" + cols + ") VALUES (" + marks + ")",
                [row.get(c) for c in RAW_COLUMNS],
            )
            self.db.commit()
            if self.write_csv:
                when = datetime.fromtimestamp(row["ts_unix"], timezone.utc)
                w, fh = self._csv_for("raw", when)
                w.writerow(row)
                fh.flush()

    def add_minute(self, row: dict) -> None:
        with self._lock:
            cols = ",".join(MIN_COLUMNS)
            marks = ",".join("?" * len(MIN_COLUMNS))
            self.db.execute(
                "INSERT OR REPLACE INTO minutes (" + cols + ") VALUES (" + marks + ")",
                [row.get(c) for c in MIN_COLUMNS],
            )
            self.db.commit()
            if self.write_csv:
                when = datetime.fromtimestamp(row["ts_unix"], timezone.utc)
                w, fh = self._csv_for("minute", when)
                w.writerow(row)
                fh.flush()

    def log_event(self, level: str, message: str) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            self.db.execute(
                "INSERT INTO events (ts_unix, ts_utc, level, message) VALUES (?,?,?,?)",
                (now.timestamp(), now.isoformat(timespec="seconds"), level, message),
            )
            self.db.commit()

    def prune(self, retain_days: int) -> int:
        """Drop raw samples older than retain_days.  Minute data is kept forever."""
        if retain_days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc).timestamp() - retain_days * 86400
        with self._lock:
            cur = self.db.execute("DELETE FROM samples WHERE ts_unix < ?", (cutoff,))
            self.db.commit()
            return cur.rowcount

    def close(self) -> None:
        for fh in (self._raw_fh, self._min_fh):
            if fh:
                fh.close()
        self.db.close()


def open_readonly(sqlite_file: str) -> sqlite3.Connection:
    """Read-only connection for the web process."""
    uri = "file:" + os.fspath(sqlite_file).replace("?", "%3f").replace("#", "%23") + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn
