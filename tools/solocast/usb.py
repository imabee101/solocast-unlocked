"""USB access to the microphone through Linux usbfs. No kernel driver is detached and nothing is claimed:
every command is a vendor request on the control endpoint. The requests are described in docs/usb-protocol.md."""
import ctypes
import fcntl
import os
import time
from dataclasses import dataclass
from pathlib import Path

from . import identity, image

STOCK, CUSTOM, LOADER = "stock", "custom", "loader"
STOCK_ID = "03f0:078b"
LOADER_IDS = ("0bda:4042", "0bda:4030")  # the second one appears after a start without a valid image

# vendor requests
ENTER_LOADER, RESTART = 0x20, 0x22
READ_REGISTER, WRITE_REGISTER, READ_CODE = 0x25, 0x24, 0x26
FLASH_ID, FLASH_READ, FLASH_WRITE, FLASH_READ_STATUS, FLASH_WRITE_STATUS, FLASH_ERASE = 0x2D, 0x2E, 0x2F, 0x30, 0x31, 0x32

# Registers that only shape the sound. Everything else can hang the mic until it is replugged.
SAFE_REGISTERS = (range(0xD270, 0xD290), range(0xD500, 0xD800))


class DeviceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Found:
    mode: str
    bus: int
    device: int
    version: str
    path: str = ""


class _Transfer(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint8), ("request", ctypes.c_uint8), ("value", ctypes.c_uint16), ("index", ctypes.c_uint16),
        ("length", ctypes.c_uint16), ("timeout", ctypes.c_uint32), ("data", ctypes.c_void_p),
    ]  # fmt: skip


_USBDEVFS_CONTROL = (3 << 30) | (ctypes.sizeof(_Transfer) << 16) | (ord("U") << 8)
_USBDEVFS_RESET = (ord("U") << 8) | 20


class _Port:
    def __init__(self, found: Found):
        path = f"/dev/bus/usb/{found.bus:03d}/{found.device:03d}"
        try:
            self.fd = os.open(path, os.O_RDWR)
        except PermissionError:
            raise DeviceError("no permission for the USB device; run this with sudo") from None

    def transfer(self, kind: int, request: int, value: int, index: int, data: bytes, timeout: int) -> bytes:
        buffer = (ctypes.c_uint8 * max(len(data), 1))(*data)
        control = _Transfer(kind, request, value, index, len(data), timeout, ctypes.addressof(buffer))
        done = fcntl.ioctl(self.fd, _USBDEVFS_CONTROL, control)
        if done != len(data):
            raise OSError(f"short transfer: request {request:02X} at {index:04X}")
        return bytes(buffer)[:done]

    def reset(self) -> None:
        fcntl.ioctl(self.fd, _USBDEVFS_RESET, 0)

    def close(self) -> None:
        os.close(self.fd)


class LinuxBus:
    """Finds and opens the microphone. tests/fake_mic.py provides the same interface."""

    sleep = staticmethod(time.sleep)

    def __init__(self, custom_id: str | None = None):
        # SOLOCAST_ID finds a microphone that still has the USB ID from before a change of identity.json.
        custom_id = custom_id or os.environ.get("SOLOCAST_ID") or identity.load().usb_id
        self.modes = {STOCK_ID: STOCK, custom_id: CUSTOM} | dict.fromkeys(LOADER_IDS, LOADER)

    def find(self) -> Found | None:
        hits = []
        for d in Path("/sys/bus/usb/devices").iterdir():
            text = lambda name: (d / name).read_text().strip()  # noqa: B023, E731
            try:
                mode = self.modes.get(f"{text('idVendor')}:{text('idProduct')}")
                if mode:
                    hits.append(Found(mode, int(text("busnum")), int(text("devnum")), text("bcdDevice"), str(d)))
            except (OSError, ValueError):
                continue  # not a device, or it just left
        if len(hits) > 1:
            raise DeviceError("more than one matching device is connected; unplug the others")
        return hits[0] if hits else None

    def open(self, found: Found) -> _Port:
        return _Port(found)


class Mic:
    def __init__(self, bus=None):
        self.bus = bus or LinuxBus()
        found = self.bus.find()
        if not found:
            raise DeviceError("microphone not found")
        self._attach(found)

    def _attach(self, found: Found) -> None:
        self.found = found
        self.port = self.bus.open(found)
        if self.mode != LOADER and self.code(image.CHIP_AT, 6) != image.CHIP:
            self.port.close()
            raise DeviceError("this USB ID belongs to a different chip")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self) -> None:
        self.port.close()

    @property
    def mode(self) -> str:
        return self.found.mode

    def get(self, request: int, length: int, index: int = 0) -> bytes:
        return self.port.transfer(0xC0, request, 0, index, bytes(length), 2000)

    def put(self, request: int, index: int = 0, data: bytes = b"", value: int = 0, timeout: int = 2000) -> None:
        self.port.transfer(0x40, request, value, index, data, timeout)

    def register(self, address: int) -> int:
        return self.get(READ_REGISTER, 1, address)[0]

    def set_register(self, address: int, value: int) -> None:
        """No checks. For sound settings use set_sound_register()."""
        self.put(WRITE_REGISTER, address, bytes([value]))

    def set_sound_register(self, address: int, value: int) -> None:
        if not any(address in r for r in SAFE_REGISTERS):
            raise DeviceError(f"{address:04X} is not a sound register; writing it could hang the microphone")
        self.set_register(address, value)

    def code(self, address: int, length: int) -> bytes:
        return self.get(READ_CODE, length, address)

    def reconnect(self, command) -> None:
        """Send a command that makes the microphone leave the bus, then wait until it is back."""
        before = self.found.device
        try:
            command()
        except OSError:
            pass  # it left before answering
        self.close()
        for _ in range(200):
            now = self.bus.find()
            if now and now.device != before:
                self.bus.sleep(1)  # let the system finish its own set-up requests
                self._attach(self.bus.find() or now)
                return
            self.bus.sleep(0.05)
        raise DeviceError("the microphone did not come back. Replug it, then run: ./solocast status")

    def restart(self) -> None:
        self.reconnect(lambda: self.put(RESTART))
