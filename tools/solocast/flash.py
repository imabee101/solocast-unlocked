"""Fail-safe flashing.

The ALC4042 has a permanent loader that no command can erase. It starts the image in flash only if the byte at
F000 is 55; otherwise it stays in the loader and waits. So this order leaves a way back at every moment:

  write    destroy the marker -> erase -> check blank -> restart (must land in the loader)
           -> write everything except the marker -> compare all 65536 bytes -> restart (loader again)
           -> start the new image once, by hand
  commit   compare again -> write the marker -> compare -> restart normally

If anything stops in between (cable, power, crash), replug the microphone and run `write` again.
docs/flashing.md explains each step.
"""
import signal
import time

from . import image, usb
from .usb import DeviceError, Mic

PAGE = 256
WINBOND_64K = b"\xef\x05"
LOCKED, OPEN = 0x8C, 0x00  # flash status register: all blocks protected / none
WP_PINS = (0xFEC0, 0xFEC6)  # bit 0 of each: write-protect pin released
LOADER_KIND = 0xC2A8  # 00 = loader entered by request, 10 = loader after a start without a valid image


class Log:
    def __init__(self):
        self.start = time.monotonic()

    def __call__(self, *text) -> None:
        print(f"{time.monotonic() - self.start:5.1f}s ", *text, flush=True)


def enter_loader(mic: Mic) -> None:
    """Flash commands only work in the loader's plain state (kind 00)."""
    if mic.mode != usb.LOADER or mic.register(LOADER_KIND):
        mic.reconnect(lambda: mic.put(usb.ENTER_LOADER, value=6))
    if mic.mode != usb.LOADER or mic.register(LOADER_KIND):
        raise DeviceError("the loader did not start; nothing was changed")
    if mic.get(usb.FLASH_ID, 3)[1:] != WINBOND_64K:
        raise DeviceError("unexpected flash chip; nothing was changed")


def dump(mic: Mic) -> bytes:
    return b"".join(mic.get(usb.FLASH_READ, PAGE, a) for a in range(0, image.SIZE, PAGE))


class unlocked:
    """Lift the write protection, and put it back on every way out."""

    def __init__(self, mic: Mic):
        self.mic = mic

    def _status(self) -> int:
        return self.mic.get(usb.FLASH_READ_STATUS, 1)[0]

    def _set_status(self, value: int) -> None:
        self.mic.put(usb.FLASH_WRITE_STATUS, data=bytes([value]))
        for _ in range(300):
            if not self._status() & 1:  # bit 0 = busy
                break
            self.mic.bus.sleep(0.01)
        if self._status() != value:
            raise DeviceError(f"flash protection reads {self._status():02X}, wanted {value:02X}")

    def __enter__(self):
        if self._status() not in (LOCKED, OPEN):
            raise DeviceError(f"unknown flash protection {self._status():02X}")
        self.pins = [self.mic.register(a) for a in WP_PINS]
        for a, v in zip(WP_PINS, self.pins):
            self.mic.set_register(a, v | 1)
        self._set_status(OPEN)

    def __exit__(self, *_):
        self._set_status(LOCKED)
        for a, v in zip(reversed(WP_PINS), reversed(self.pins)):
            self.mic.set_register(a, v)


def start_by_hand(mic: Mic) -> None:
    """What the loader does after a good marker, done with register writes. Gone after the next restart."""
    mic.set_register(0xFE96, 0x10)
    mic.set_register(0xFEB8, 0x82)
    mic.set_register(0xFED0, mic.register(0xFED0) | 0x0F)
    for a, v in ((0xFE9A, 0xEF), (0xFE9B, 0x05), (0xFEBA, 0x00), (0xFF41, 0x80)):
        mic.set_register(a, v)
    mic.reconnect(lambda: mic.set_register(0xFFB7, 0xC8))


def _restart_into_loader(mic: Mic, why: str, log) -> None:
    mic.restart()
    log(f"restarted {why}: {mic.mode}")
    if mic.mode != usb.LOADER:
        raise DeviceError("expected the loader. Stopping; the microphone is running and was not harmed")
    enter_loader(mic)


def _without_marker(data: bytes) -> bytes:
    return data[: image.MARKER] + b"\xff" + data[image.MARKER + 1 :]


def _no_interrupts() -> None:
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, signal.SIG_IGN)


def read(mic: Mic) -> bytes:
    enter_loader(mic)
    data = dump(mic)
    mic.restart()
    return data


def write(mic: Mic, data: bytes, save_backup, log=None) -> None:
    """`save_backup(bytes)` receives the old content before anything is changed."""
    log = log or Log()
    image.check_shape(data)
    body = _without_marker(data)
    _no_interrupts()
    enter_loader(mic)
    old = dump(mic)
    save_backup(old)
    log("loader reached, current flash saved")

    with unlocked(mic):
        # Programming can only clear bits, so 55 -> 00 needs no erase. A power cut during the erase can then
        # no longer leave a valid marker on top of half-erased code.
        if old[image.MARKER] != 0x00:
            mic.put(usb.FLASH_WRITE, image.MARKER, b"\0")
        if mic.get(usb.FLASH_READ, 1, image.MARKER) != b"\0":
            raise DeviceError("the start marker could not be cleared; the old firmware is still complete")
        mic.put(usb.FLASH_ERASE, timeout=8000)
    if dump(mic).strip(b"\xff"):
        raise DeviceError("the erase was incomplete. The loader is still in control: run write again")
    log("erased and checked blank")
    _restart_into_loader(mic, "with a blank chip", log)

    with unlocked(mic):
        for a in range(0, image.SIZE, PAGE):
            page = body[a : a + PAGE]
            if page.strip(b"\xff"):
                mic.put(usb.FLASH_WRITE, a, page)
    wrong = sum(x != y for x, y in zip(dump(mic), body))
    log(f"written and read back, {wrong} bytes differ")
    if wrong:
        raise DeviceError("the comparison failed. The start marker was not written: run write again")
    _restart_into_loader(mic, "without a marker", log)

    start_by_hand(mic)
    log(f"started once by hand: {mic.mode} {mic.found.version}")
    if mic.mode == usb.LOADER:
        raise DeviceError("the image did not start. The loader is still in control: run write again")


def commit(mic: Mic, data: bytes, log=None) -> None:
    log = log or Log()
    image.check_shape(data)
    _no_interrupts()
    enter_loader(mic)
    now = dump(mic)
    if now == data:
        log("this image is already permanent")
    elif now != _without_marker(data):
        raise DeviceError("the flash does not hold this image. Nothing was changed: run write first")
    else:
        with unlocked(mic):
            mic.put(usb.FLASH_WRITE, image.MARKER, bytes([image.MARKER_VALID]))
        if dump(mic) != data:
            raise DeviceError("the comparison failed after writing the marker. Run write again")
        log("marker written, all 65536 bytes match")
    mic.restart()
    log(f"normal start: {mic.mode} {mic.found.version}")
    if mic.mode == usb.LOADER:
        raise DeviceError("the image did not start. The loader is still in control: run write again")
