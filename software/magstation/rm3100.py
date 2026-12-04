"""
PNI RM3100 3-axis geomagnetic sensor driver (I2C).

Register map and cycle-count/gain table taken from the PNI RM3100 datasheet and
cross-checked against HamSCI/wittend rm3100-runMag (device_defs.h).

Default wiring for the TangerineSDR / PSWS magnetometer kit:
    RM3100 on the REMOTE extender board, reached over Cat5e/6 through the
    I2C bus extender on the LOCAL (Pi HAT) board.  Default address 0x20.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

# ---------------------------------------------------------------- registers --
REG_POLL = 0x00      # single-measurement trigger
REG_CMM = 0x01       # continuous measurement mode
REG_CCX = 0x04       # cycle counts, 6 bytes: CCX_H CCX_L CCY_H CCY_L CCZ_H CCZ_L
REG_TMRC = 0x0B      # continuous-mode update rate
REG_MX = 0x24        # results, 9 bytes: MX[2:0] MY[2:0] MZ[2:0], big-endian 24-bit
REG_BIST = 0x33      # built-in self test
REG_STATUS = 0x34    # bit7 = DRDY
REG_HSHAKE = 0x35
REG_REVID = 0x36     # expected 0x22

EXPECTED_REVID = 0x22

# POLL: bit4=PMX bit5=PMY bit6=PMZ  -> 0x70 polls all three axes
POLL_ALL = 0x70

# CMM: bit0=START bit2:3=DRDM bit4=CMX bit5=CMY bit6=CMZ
# 0x79 = all axes + DRDM "DRDY after all axes" + START
CMM_ALL_START = 0x79

STATUS_DRDY = 0x80

# TMRC continuous-mode rates (only used in continuous mode)
TMRC_RATES = {
    600.0: 0x92, 300.0: 0x93, 150.0: 0x94, 75.0: 0x95,
    37.0: 0x96, 18.0: 0x97, 9.0: 0x98, 4.5: 0x99,
    2.3: 0x9A, 1.2: 0x9B, 0.6: 0x9C, 0.3: 0x9D,
    0.15: 0x9E, 0.075: 0x9F,
}

# Gain in LSB per microtesla for the standard cycle counts.
# The datasheet's linear fit is gain ~= 0.3671 * CC + 1.5
GAIN_TABLE = {50: 20.0, 100: 38.0, 200: 75.0, 300: 113.0, 400: 150.0, 800: 300.0}


def gain_for_cycle_count(cc: int) -> float:
    """LSB per microtesla for a given cycle count."""
    if cc in GAIN_TABLE:
        return GAIN_TABLE[cc]
    return 0.3671 * cc + 1.5


@dataclass
class MagSample:
    """One tri-axial reading, in sensor-frame microtesla plus raw counts."""
    x_ut: float
    y_ut: float
    z_ut: float
    x_raw: int
    y_raw: int
    z_raw: int

    @property
    def total_ut(self) -> float:
        return (self.x_ut ** 2 + self.y_ut ** 2 + self.z_ut ** 2) ** 0.5


def _s24(b0: int, b1: int, b2: int) -> int:
    """Big-endian signed 24-bit from three bytes."""
    v = (b0 << 16) | (b1 << 8) | b2
    return v - (1 << 24) if v & 0x800000 else v


class RM3100:
    def __init__(self, bus, address: int = 0x20, cycle_count: int = 400):
        """
        bus          an smbus2.SMBus (or compatible) instance
        address      I2C address, 0x20..0x23 depending on the board's SA0/SA1 jumpers
        cycle_count  higher = lower noise, slower.  400 gives ~150 LSB/uT (<10 nT),
                     which is what the HamSCI PSWS deployment uses.
        """
        self.bus = bus
        self.address = address
        self.cycle_count = cycle_count
        self.gain = gain_for_cycle_count(cycle_count)
        self._continuous = False

    # ------------------------------------------------------------ low level --
    def _write(self, reg: int, data: list[int]) -> None:
        self.bus.write_i2c_block_data(self.address, reg, data)

    def _read(self, reg: int, length: int) -> list[int]:
        return list(self.bus.read_i2c_block_data(self.address, reg, length))

    # ----------------------------------------------------------- management --
    def revid(self) -> int:
        return self._read(REG_REVID, 1)[0]

    def probe(self) -> bool:
        """True if a chip answering like an RM3100 is present."""
        try:
            return self.revid() == EXPECTED_REVID
        except OSError:
            return False

    def configure(self) -> None:
        """Set cycle counts on all three axes and stop continuous mode."""
        self._write(REG_CMM, [0x00])          # stop CMM so writes take effect
        self._continuous = False
        cc = self.cycle_count
        hi, lo = (cc >> 8) & 0xFF, cc & 0xFF
        self._write(REG_CCX, [hi, lo, hi, lo, hi, lo])
        self.gain = gain_for_cycle_count(cc)

    def read_cycle_counts(self) -> tuple[int, int, int]:
        d = self._read(REG_CCX, 6)
        return ((d[0] << 8) | d[1], (d[2] << 8) | d[3], (d[4] << 8) | d[5])

    def start_continuous(self, rate_hz: float = 1.2) -> None:
        """Free-running mode.  Timestamps are less deterministic than poll mode."""
        key = min(TMRC_RATES, key=lambda r: abs(r - rate_hz))
        self._write(REG_TMRC, [TMRC_RATES[key]])
        self._write(REG_CMM, [CMM_ALL_START])
        self._continuous = True

    def stop_continuous(self) -> None:
        self._write(REG_CMM, [0x00])
        self._continuous = False

    def data_ready(self) -> bool:
        return bool(self._read(REG_STATUS, 1)[0] & STATUS_DRDY)

    # ------------------------------------------------------------ measuring --
    def measurement_time_s(self) -> float:
        """Rough single-measurement time for all three axes, with headroom."""
        # ~36.2 us per cycle per axis plus fixed overhead
        return 3 * (self.cycle_count * 36.2e-6 + 1.5e-3)

    def poll_once(self, timeout_s: float | None = None) -> MagSample:
        """
        Trigger one three-axis measurement and return it.

        Poll mode is preferred for a logging station: the host decides exactly
        when each sample is taken, so the UTC timestamp means something.
        """
        if self._continuous:
            self.stop_continuous()
        if timeout_s is None:
            timeout_s = max(0.25, self.measurement_time_s() * 4)

        self._write(REG_POLL, [POLL_ALL])
        deadline = time.monotonic() + timeout_s
        sleep = self.measurement_time_s() / 4
        while not self.data_ready():
            if time.monotonic() > deadline:
                raise TimeoutError("RM3100 DRDY never asserted (check cable/power)")
            time.sleep(sleep)
        return self._read_results()

    def read_latest(self) -> MagSample:
        """Read the result registers without triggering (continuous mode)."""
        return self._read_results()

    def _read_results(self) -> MagSample:
        d = self._read(REG_MX, 9)
        xr = _s24(d[0], d[1], d[2])
        yr = _s24(d[3], d[4], d[5])
        zr = _s24(d[6], d[7], d[8])
        g = self.gain
        return MagSample(xr / g, yr / g, zr / g, xr, yr, zr)

    # ----------------------------------------------------------- self-test  --
    def self_test(self) -> dict:
        """
        Run the RM3100 built-in self test (LR periods, 1 sample).
        Returns the raw BIST byte plus a per-axis pass/fail decode.
        """
        self.stop_continuous()
        # 0x8F: STE=1, enable X/Y/Z BIST, LR periods = 0b11 (longest)
        self._write(REG_BIST, [0x8F])
        self._write(REG_POLL, [POLL_ALL])
        time.sleep(max(0.05, self.measurement_time_s() * 3))
        raw = self._read(REG_BIST, 1)[0]
        self._write(REG_BIST, [0x00])
        return {
            "raw": raw,
            "x_ok": bool(raw & 0x10),
            "y_ok": bool(raw & 0x20),
            "z_ok": bool(raw & 0x40),
            "sto": bool(raw & 0x80),
        }
