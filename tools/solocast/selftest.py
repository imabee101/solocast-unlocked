"""Does the running custom image behave? Run it after `write`, before `commit`. Takes about a minute."""
import time

import numpy as np

from . import audio, identity, usb
from .usb import Mic

ME = identity.load()
START_UP = {0xD285: 0x02, 0xD282: 0x02}  # boost off, gentle low cut on


def run() -> bool:
    good = True

    def check(name, passed, info=""):
        nonlocal good
        good &= bool(passed)
        print("PASS" if passed else "FAIL", f"{name}:", info, flush=True)

    with Mic() as mic, audio.released():
        check("identity", mic.mode == usb.CUSTOM and mic.found.version == ME.bcd, f"{mic.mode} {mic.found.version}")
        settings = lambda: {a: mic.register(a) for a in START_UP}  # noqa: E731
        check("sound settings at start", settings() == START_UP, _hex(settings()))
        for rate in (44100, 48000, 96000):
            with audio.AlsaRecorder(rate, rate // 1000) as r:
                time.sleep(2.5)
                errors = r.stop()
            x = r.samples()[rate // 2 :]
            level = float(audio.db((x**2).mean())) if len(x) else -999
            check(f"{rate} Hz, 24 bit", len(x) > rate and -100 < level < -5 and "xrun" not in errors, f"{len(x)} frames, {level:.1f} dBFS")
        check("sound settings survive format changes", settings() == START_UP, _hex(settings()))
        for rate, period, seconds in ((48000, 48, 14), (96000, 48, 14), (48000, 12, 6)):
            check(f"steady at {rate} Hz, {period * 1000 / rate:.2f} ms blocks", *_steady(rate, period, seconds))
    print("ALL PASS" if good else "PROBLEMS: do not commit this image")
    return good


def _hex(registers: dict) -> str:
    return " ".join(f"{a:04X}={v:02X}" for a, v in registers.items())


def _steady(rate: int, period: int, seconds: float) -> tuple[bool, str]:
    """Lost audio shows up as fewer frames than the clock says there should be."""
    with audio.AlsaRecorder(rate, period) as r:
        time.sleep(seconds)
        errors = r.stop()
    t = r.arrivals()
    t = t[len(t) // 10 :]
    slope, _ = np.polyfit(t[:, 1], t[:, 0], 1)
    missing = (t[-1, 0] - t[0, 0]) * rate - (t[-1, 1] - t[0, 1])
    # One 1 ms USB transfer more or less is only a matter of when the reader woke up.
    passed = "xrun" not in errors and "gone" not in errors and abs(missing) < rate / 1000 * 1.8
    return passed, f"{errors.count('xrun')} errors, {missing:+.0f} frames against the clock, real rate {1 / slope:.1f} Hz"
