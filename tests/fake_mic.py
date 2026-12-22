"""A simulated ALC4042: permanent loader, write-protected flash, restarts, and power that can fail at any moment."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from solocast import image, usb  # noqa: E402
from solocast.usb import Found  # noqa: E402


class PowerLost(Exception):
    pass


def synthetic_image(fill: int = 1, product: bytes = image.PRODUCT_STOCK) -> bytes:
    """Has the shape of a real image, contains none of HP's code."""
    data = bytearray(random.Random(fill).randbytes(0xC000).ljust(image.SIZE, b"\xff"))
    data[0] = 0x02
    data[image.CHIP_AT : image.CHIP_AT + 6] = image.CHIP
    data[image.PRODUCT_AT : image.PRODUCT_AT + 16] = product.ljust(16, b"\0")
    data[image.MARKER : image.MARKER + 2] = b"\x55\xa5"
    return bytes(data)


class FakeMic:
    """Both the bus (find, open, sleep) and the port (transfer, close)."""

    def __init__(self, flash: bytes, complete=(), power_fails_after=None, seed=0):
        self.flash = bytearray(flash)
        self.complete = {bytes(flash), *complete}  # images that run; anything else with a marker is a brick
        self.power = power_fails_after
        self.random = random.Random(seed)
        self.device, self.transfers, self.status = 1, 0, 0x8C
        self.registers, self.log = {}, []
        self.erase_works, self.stuck = True, {}
        self.power_on()

    # bus
    def sleep(self, _seconds):
        pass

    def find(self):
        return Found(self.mode, 1, self.device, "4112")

    def open(self, _found):
        return self

    def close(self):
        pass

    # device
    def power_on(self):
        """What the permanent loader does at every start."""
        self.registers.clear()
        self.device += 1
        if self.flash[image.MARKER] == image.MARKER_VALID:
            self.run()
        else:
            self.mode, self.registers[0xC2A8] = usb.LOADER, 0x10

    def run(self):
        full = bytes(self.flash[: image.MARKER]) + b"\x55" + bytes(self.flash[image.MARKER + 1 :])
        if full not in self.complete:
            raise AssertionError("BRICK: the loader started an incomplete image")
        self.mode = usb.CUSTOM

    def writable(self):
        return self.status == 0 and self.registers.get(0xFEC0, 0) & 1 and self.registers.get(0xFEC6, 0) & 1

    def transfer(self, kind, request, value, index, data, _timeout):
        dying = self.power is not None and self.transfers >= self.power
        self.transfers += 1
        if kind == 0xC0:
            if dying:
                raise PowerLost
            return self.read(request, index, len(data))
        self.log.append((request, index, len(data)))
        self.write(request, value, index, data, dying)
        if dying:
            raise PowerLost
        return data

    def read(self, request, index, length):
        loader = self.mode == usb.LOADER and not self.registers.get(0xC2A8)
        if request == usb.READ_REGISTER:
            return bytes(self.registers.get(index + i, 0) for i in range(length))
        if request == usb.READ_CODE:
            return bytes(self.flash[index : index + length])
        assert loader, f"request {request:02X} outside the loader"
        if request == usb.FLASH_ID:
            return b"\xff\xef\x05"
        if request == usb.FLASH_READ:
            return bytes(self.flash[index : index + length])
        if request == usb.FLASH_READ_STATUS:
            return bytes([self.status])
        raise AssertionError(f"unknown read request {request:02X}")

    def write(self, request, value, index, data, dying):
        if request == usb.WRITE_REGISTER:
            self.registers[index] = data[0]
            if index == 0xFFB7 and data[0] == 0xC8 and not dying:
                self.device += 1
                self.run()
            return
        if request == usb.RESTART:
            return self.power_on()
        if request == usb.ENTER_LOADER:
            assert value == 6
            self.device += 1
            self.registers.clear()
            self.mode = usb.LOADER
            return
        assert self.mode == usb.LOADER and not self.registers.get(0xC2A8), f"request {request:02X} outside the loader"
        if request == usb.FLASH_WRITE_STATUS:
            if self.registers.get(0xFEC0, 0) & 1 and self.registers.get(0xFEC6, 0) & 1:
                self.status = data[0]
        elif request == usb.FLASH_ERASE:
            if self.writable() and self.erase_works:
                for a in range(image.SIZE):
                    # Interrupted: some bytes are blank, some are untouched.
                    if not dying or self.random.random() < 0.5:
                        self.flash[a] = 0xFF
        elif request == usb.FLASH_WRITE:
            assert index % 256 + len(data) <= 256, "crosses a flash page"
            if self.writable():
                for i, new in enumerate(data):
                    if dying and self.random.random() < 0.5:
                        continue
                    self.flash[index + i] &= new  # programming can only clear bits
                    self.flash[index + i] &= self.stuck.get(index + i, 0xFF)
        else:
            raise AssertionError(f"unknown write request {request:02X}")
