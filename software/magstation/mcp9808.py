"""
MCP9808 temperature sensor (I2C).

The PSWS magnetometer kit carries one on the local (Pi HAT) board at 0x18 and
one on the remote sensor board at 0x19.  Remote temperature matters: the RM3100
has a small thermal coefficient and the HamSCI analysis chain wants to know the
sensor's ambient temperature.
"""

from __future__ import annotations

REG_CONFIG = 0x01
REG_AMBIENT = 0x05
REG_MANUF_ID = 0x06   # 0x0054
REG_DEVICE_ID = 0x07  # 0x0400
REG_RESOLUTION = 0x08

RES_0_0625C = 0x03  # 16-bit, ~250 ms conversion


class MCP9808:
    def __init__(self, bus, address: int = 0x18):
        self.bus = bus
        self.address = address

    def _read16(self, reg: int) -> int:
        d = self.bus.read_i2c_block_data(self.address, reg, 2)
        return (d[0] << 8) | d[1]

    def probe(self) -> bool:
        try:
            return self._read16(REG_MANUF_ID) == 0x0054
        except OSError:
            return False

    def set_resolution(self, res: int = RES_0_0625C) -> None:
        self.bus.write_i2c_block_data(self.address, REG_RESOLUTION, [res & 0x03])

    def read_c(self) -> float:
        raw = self._read16(REG_AMBIENT)
        temp = (raw & 0x0FFF) / 16.0
        if raw & 0x1000:          # sign bit
            temp -= 256.0
        return temp
