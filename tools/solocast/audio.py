"""Getting audio out of the microphone, through PipeWire (as an app would) or straight from ALSA."""
import contextlib
import os
import struct
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

from . import identity
from .usb import DeviceError

ME = identity.load()


def as_user(command: list[str]) -> list[str]:
    """PipeWire belongs to the desktop user, also when this runs under sudo."""
    uid = os.environ.get("SUDO_UID")
    if os.geteuid() or not uid:
        return command
    return ["sudo", "-n", "-u", f"#{uid}", "env", f"XDG_RUNTIME_DIR=/run/user/{uid}", *command]


def run_as_user(*command: str) -> str:
    return subprocess.run(as_user(list(command)), capture_output=True, text=True).stdout.strip()


class Recorder:
    """Records in the background and remembers when each piece arrived."""

    def __init__(self, command: list[str], decode):
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self.pieces: list[tuple[float, bytes]] = []
        self.thread = threading.Thread(target=decode, args=(self,), daemon=True)
        self.thread.start()

    def stop(self) -> str:
        """Returns what the recorder printed as errors."""
        self.process.terminate()
        self.thread.join(2)
        return self.process.stderr.read().decode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.stop()


class AppRecorder(Recorder):
    """What an ordinary PipeWire app receives. 48 kHz stereo float."""

    def __init__(self, source: str = ME.source, latency: int = 64, monitor=False):
        command = ["stdbuf", "-o0", "pw-record", "--target", source, "--rate", "48000", "--channels", "2", "--format", "f32"]
        command += ["--latency", str(latency), *(["-P", "{ stream.capture.sink=true }"] if monitor else []), "--raw", "-"]
        super().__init__(as_user(command), self._read)

    @staticmethod
    def _read(self):
        while data := os.read(self.process.stdout.fileno(), 65536):
            self.pieces.append((time.monotonic(), data))

    def samples(self) -> np.ndarray:
        raw = b"".join(d for _, d in list(self.pieces))
        return np.frombuffer(raw[: len(raw) // 8 * 8], "<f4").reshape(-1, 2)

    def arrivals(self) -> np.ndarray:
        """(time, total frames so far) for every piece."""
        times, sizes = zip(*[(t, len(d)) for t, d in list(self.pieces)])
        return np.column_stack((times, np.cumsum(sizes) // 8))


class AlsaRecorder(Recorder):
    """The microphone itself, 24 bit, without PipeWire. Use inside released()."""

    def __init__(self, rate: int = 48000, period: int = 48):
        super().__init__([helper("capture"), f"hw:{alsa_card()},0", str(rate), str(period)], self._read)

    @staticmethod
    def _read(self):
        stream = self.process.stdout

        def exactly(n):
            data = b""
            while len(data) < n:
                piece = stream.read(n - len(data))
                if not piece:
                    return None
                data += piece
            return data

        while head := exactly(12):
            when, frames = struct.unpack("<di", head)
            data = exactly(frames * 6)
            if data is None:
                return
            self.pieces.append((when, data))

    def samples(self) -> np.ndarray:
        b = np.frombuffer(b"".join(d for _, d in list(self.pieces)), np.uint8).reshape(-1, 2, 3).astype(np.int32)
        x = b[..., 0] | b[..., 1] << 8 | b[..., 2] << 16
        return ((x ^ 0x800000) - 0x800000) / 2**23

    def arrivals(self) -> np.ndarray:
        times, sizes = zip(*[(t, len(d)) for t, d in list(self.pieces)])
        return np.column_stack((times, np.cumsum(sizes) // 6))


def helper(name: str) -> str:
    """Path of a small C program from tools/, compiled when needed."""
    source, program = identity.ROOT / "tools" / f"{name}.c", identity.ROOT / "build" / name
    if not program.exists() or program.stat().st_mtime < source.stat().st_mtime:
        program.parent.mkdir(exist_ok=True)
        subprocess.run(["cc", "-O2", "-Wall", "-o", str(program), str(source), "-lasound"], check=True)
    return str(program)


def alsa_card() -> str:
    for d in Path("/proc/asound").glob("card[0-9]*"):
        with contextlib.suppress(OSError):
            if (d / "usbid").read_text().strip() == ME.usb_id:
                return d.name[4:]
    raise DeviceError("the microphone has no ALSA card; is the custom firmware running?")


@contextlib.contextmanager
def released():
    """Take the microphone away from PipeWire, and give it back afterwards."""
    run_as_user("pactl", "set-card-profile", ME.card, "off")
    time.sleep(1)
    try:
        yield
    finally:
        run_as_user("pactl", "set-card-profile", ME.card, "input:analog-stereo")


def db(power) -> np.ndarray:
    return 10 * np.log10(np.asarray(power) + 1e-15)
