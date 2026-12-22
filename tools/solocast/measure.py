"""Measurements used to decide what goes into the firmware and the driver. docs/measurements.md explains the methods."""
import contextlib
import os
import random
import subprocess
import time
from pathlib import Path

import numpy as np

from . import audio, identity
from .audio import AlsaRecorder, AppRecorder, Recorder, db
from .usb import DeviceError, Mic

ME = identity.load()
MUTE = 0xD284  # bit 0: digital mute, acts at once
EDGES = (45, 90, 130, 200, 400, 1000, 3000, 8000, 14000, 18000, 23500)


def level(source: str = ME.source, seconds: float = 3) -> None:
    with AppRecorder(source) as r:
        time.sleep(seconds)
    x = r.samples()
    x = x[len(x) // 3 :]  # skip the start
    if not len(x):
        raise DeviceError(f"no audio from {source}")
    rms, peak = float(db((x**2).mean())), float(db(np.abs(x).max() ** 2))
    print(f"{source}: rms {rms:.1f} dBFS, peak {peak:.1f} dBFS, {len(x)} frames")


def delay(raw: bool = False, seconds: float = 12, rate: int = 48000) -> None:
    """Mute inside the microphone and time when the silence reaches a reader."""
    if raw:
        with audio.released():
            _delay(lambda: AlsaRecorder(rate, rate // 1000), rate, seconds, "raw ALSA")
    else:
        _delay(AppRecorder, 48000, seconds, "PipeWire app")


def _delay(recorder, rate: int, seconds: float, name: str) -> None:
    marks = []
    with Mic() as mic, recorder() as r:
        time.sleep(1.5)
        normal = mic.register(MUTE)
        end = time.monotonic() + seconds
        try:
            while time.monotonic() < end:
                time.sleep(0.06 + random.random() * 0.03)  # do not lock to the USB frame clock
                before = time.monotonic()
                mic.set_sound_register(MUTE, normal | 1)
                marks.append((before + time.monotonic()) / 2)
                time.sleep(0.1)
                mic.set_sound_register(MUTE, normal)
                time.sleep(0.06)
        finally:
            mic.set_sound_register(MUTE, normal)
        time.sleep(0.15)
    x, t = r.samples()[:, 0], r.arrivals()
    # The difference between neighbours ignores rumble, which fades slowly after a mute.
    loud, w, found = np.abs(np.diff(x)), rate // 2000, []
    for mark in marks:
        first = int(t[max(np.searchsorted(t[:, 0], mark) - 1, 0), 1])
        s = np.convolve(loud[first : first + rate // 10], np.ones(w) / w, "valid")
        if len(s) < rate // 12:
            continue
        before, after = np.median(s[: 2 * w]), s[rate // 20 : rate * 3 // 40].mean()
        hit = np.nonzero(s < after + (before - after) / 4)[0]
        if before > 3 * after and len(hit):
            found.append((t[np.searchsorted(t[:, 1], first + hit[0]), 0] - mark) * 1000)
    if len(found) < 5:
        raise DeviceError("too few clear marks; make some steady noise near the microphone and try again")
    p10, p50, p90 = np.percentile(found, (10, 50, 90))
    print(f"microphone to {name}: median {p50:.1f} ms, p10 {p10:.1f}, p90 {p90:.1f}, {len(found)} of {len(marks)} marks used")


def abtest(settings: dict[int, int], pairs: int = 12, source: str = ME.source) -> None:
    """Old, new, old, over and over: each comparison is between neighbours in time, so a drifting room cancels out."""
    with Mic() as mic, AppRecorder(source) as r:
        old = {a: mic.register(a) for a in settings}
        time.sleep(1.5)

        def spectrum(values):
            for a, v in values.items():
                mic.set_sound_register(a, v)
            time.sleep(0.09 + 0.18)
            return _bands(r.samples()[-int(0.18 * 48000) :, 0], 4096, low_quarter=True)

        rows = []
        try:
            for _ in range(pairs):
                a, b, c = spectrum(old), spectrum(settings), spectrum(old)
                rows.append(b - (a + c) / 2)
            taken = {a: mic.register(a) for a in settings}
        finally:
            for a, v in old.items():
                mic.set_sound_register(a, v)
    rows = np.array(rows)
    error = 1.25 * rows.std(0) / np.sqrt(pairs)
    print("change:", ", ".join(f"{a:04X} {old[a]:02X} -> {v:02X}" + ("" if taken[a] == v else f" (reads {taken[a]:02X})") for a, v in settings.items()))
    print("Hz from  ", " ".join(f"{e:6d}" for e in EDGES[:-1]))
    print("change dB", " ".join(f"{v:6.1f}" for v in np.median(rows, 0)))
    print("+/- dB   ", " ".join(f"{v:6.1f}" for v in error))
    print("All registers are back to their old values. Less noise only counts if the voice does not drop with it.")


def _bands(x: np.ndarray, n: int, low_quarter=False, edges=EDGES) -> np.ndarray:
    w = np.hanning(n)
    frames = np.array([x[i : i + n] for i in range(0, len(x) - n + 1, n // 2)])
    p = np.abs(np.fft.rfft((frames - frames.mean(1, keepdims=True)) * w)) ** 2 / (w**2).sum() / n * 2
    f = np.fft.rfftfreq(n, 1 / 48000)
    bands = np.array([p[:, (f >= a) & (f < b)].sum(1) for a, b in zip(edges, edges[1:])])
    return db(np.percentile(bands, 25, axis=1) if low_quarter else bands.mean(1))


def bleed(file: Path, seconds: float = 20, source: str = ME.source) -> None:
    """Play a file on the default output and find the part of the microphone signal that follows it."""
    sink = audio.run_as_user("pactl", "get-default-sink")
    with AppRecorder(sink, monitor=True) as played, AppRecorder(source) as heard:
        time.sleep(1)
        player = subprocess.Popen(audio.as_user(["pw-play", str(file)]), stderr=subprocess.DEVNULL)
        time.sleep(seconds)
        ended = player.poll() is not None
        player.terminate()
    if ended:
        raise DeviceError(f"the file ended before {seconds:.0f} s; use a longer one or --seconds")
    n = int(48000 * min(10, seconds - 2))
    a, b = played.samples()[-n:].mean(1), heard.samples()[-n:].mean(1)
    size = 2 ** int(np.ceil(np.log2(2 * n)))
    c = np.fft.irfft(np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size)), size)
    c = np.r_[c[-24000:], c[:24000]]
    shift = int(np.argmax(np.abs(c))) - 24000
    a, b = (a[: len(b) - shift], b[shift:]) if shift >= 0 else (a[-shift:], b[:shift])
    m, block, w = min(len(a), len(b)), 8192, np.hanning(8192)
    starts = range(0, m - block, block // 2)
    A = np.array([np.fft.rfft(a[i : i + block] * w) for i in starts])
    B = np.array([np.fft.rfft(b[i : i + block] * w) for i in starts])
    pa, pb = (np.abs(A) ** 2).mean(0), (np.abs(B) ** 2).mean(0)
    shared = np.abs((np.conj(A) * B).mean(0)) ** 2 / (pa * pb + 1e-30)
    shared = np.maximum(shared - 1.5 / len(starts), 0)  # chance alone gives about this much
    f = np.fft.rfftfreq(block, 1 / 48000)
    voice = (f > 150) & (f < 8000)
    share = (pb * shared)[voice].sum() / pb[voice].sum()
    print(f"playback {float(db((a**2).mean())):.1f} dBFS; {100 * share:.1f}% of the microphone's power follows it (best match at {shift / 48:.1f} ms)")
    print("Below about 1%, with a match time that jumps between runs, there is nothing to find.")


def compare(before: Path, after: Path, original: Path) -> None:
    """Two processed versions of one recording: level per band, in speech and in pauses."""

    def load(path):
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], stdout=subprocess.PIPE, check=True
        ).stdout
        return np.frombuffer(raw, "<f4")

    n = 2048
    x = [load(p) for p in (original, before, after)]
    k = min(map(len, x)) // n
    x = [v[: k * n].reshape(k, n) for v in x]
    loudness = (x[0] ** 2).mean(1)
    quiet, loud = np.quantile(loudness, (0.3, 0.6))
    print("Hz from      ", " ".join(f"{e:6d}" for e in EDGES[:-1]))
    for name, pick in (("speech", loudness > loud), ("pauses", loudness < quiet)):
        a, b = (_bands(v[pick].reshape(-1), n) for v in x[1:])
        print(f"{name}: before", " ".join(f"{v:6.1f}" for v in a))
        print(f"{name}: change", " ".join(f"{v:6.1f}" for v in b - a))


@contextlib.contextmanager
def busy(seconds: float):
    """Keep every CPU thread busy. Ends by itself even if this program is killed."""
    silent = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    command = ["timeout", str(int(seconds) + 30), "sh", "-c", "while :; do :; done"]
    load = [subprocess.Popen(command, **silent) for _ in range(os.cpu_count() or 1)]
    try:
        yield len(load)
    finally:
        for p in load:
            p.terminate()


def margins(seconds: float = 40) -> None:
    """One recording under full load, judged for every block size and every headroom at once."""
    with audio.released(), busy(seconds) as threads:
        time.sleep(1)
        done = subprocess.run([audio.helper("lateness"), f"hw:{audio.alsa_card()},0", str(seconds)], stdout=subprocess.PIPE, check=True)
    t = np.frombuffer(done.stdout, [("planned", "<f8"), ("real", "<f8"), ("frames", "<i8")])[4000:]  # skip 1 s of start-up
    planned, real, frames = t["planned"], t["real"], t["frames"]
    woke = (real - planned) * 48000
    # Frames that should have been there by then. The mic's own clock is fitted, so only lateness remains.
    slope, offset = np.polyfit(real, frames, 1)
    late = slope * real + offset - frames
    late -= np.percentile(late, 1)
    show = (50, 99, 99.9, 99.99, 100)
    print(f"{seconds:.0f} s with {threads} busy threads, {len(t)} wake-ups. Lateness in samples (48 = 1 ms):")
    print("              " + " ".join(f"{p:>7}%" for p in show))
    print("  reader      " + " ".join(f"{v:8.1f}" for v in np.percentile(woke, show)))
    print("  USB audio   " + " ".join(f"{v:8.1f}" for v in np.percentile(late, show)))
    print("Separate moments when that would have been too late, by block size and headroom:")
    print("  headroom " + " ".join(f"{h:6d}" for h in (0, 16, 32, 48, 64, 96, 128, 192, 256)))
    for block in (32, 64, 128, 256):
        row = []
        for headroom in (0, 16, 32, 48, 64, 96, 128, 192, 256):
            # The driver plans to find block + headroom frames, and must finish within one block.
            bad = (late > headroom + 48) | (woke > block)
            row.append(int((np.diff(np.r_[0, bad.astype(int)]) == 1).sum()))
        print(f"  block {block:3d} " + " ".join(f"{v:6d}" for v in row))


def stress(seconds: float = 45, source: str = ME.source) -> bool:
    """Load every CPU thread while an app records and another one plays. Good means: no audio errors in the driver,
    and the recording app received every sample.

    The apps use the Pulse interface, like browsers and chat programs do. pw-record is no good here: it handles
    audio in its main thread, without realtime priority, and fails by itself under load."""

    def errors() -> dict[str, int]:
        table = subprocess.run(["pw-top", "-b", "-n", "2"], capture_output=True, text=True).stdout.split("QUANT")[-1]
        out = {}
        for line in table.splitlines()[1:]:
            fields = line.split()
            last = max((i for i, f in enumerate(fields) if f.endswith("us") or f == "---"), default=None)
            if last is not None and fields[0] == "R" and len(fields) > last + 3 and fields[last + 3].isdigit():
                out[fields[-1]] = int(fields[last + 3])
        return out

    form = ["--rate=48000", "--channels=2", "--format=float32le", "--raw", "--latency-msec=10"]
    silent = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    with busy(seconds) as threads, contextlib.ExitStack() as cleanup, open("/dev/zero", "rb") as zero:
        cleanup.callback(subprocess.Popen(["pacat", "--playback", *form], stdin=zero, **silent).terminate)
        with Recorder(["parec", f"--device={source}", *form], AppRecorder._read) as r:
            time.sleep(4)
            first, begin = errors(), len(r.pieces)
            time.sleep(seconds)
            last, pieces = errors(), list(r.pieces)[begin:]
    if source not in last:
        raise DeviceError(f"{source} was not running")
    new = {k: last[k] - first.get(k, 0) for k in last}
    elapsed = pieces[-1][0] - pieces[0][0]
    missing = elapsed * 48000 - sum(len(d) for _, d in pieces[1:]) / 8
    print(f"{seconds:.0f} s with {threads} busy threads. New errors:")
    for name, count in new.items():
        print(f"  {count:3d}  {name}")
    print(f"The app is missing {max(missing, 0) / 48:.1f} ms of {elapsed:.1f} s (up to about 15 ms is timing only)")
    return not new[source] and missing < 0.015 * 48000


def usb_speed(mode: str) -> None:
    """EXPERIMENT, until the next restart. High speed cuts about 0.6 ms, but the link dropped twice in 20 minutes."""
    high = mode != "full"
    with Mic() as mic:
        if high:
            mic.set_register(0xC5F0, int(mode[4:]))
        try:
            mic.set_register(0xC113, int(high))
            for a in (0xFA00, 0xFA11):
                mic.set_register(a, mic.register(a) & 0xBF | (0 if high else 0x40))
            mic.port.reset()
        except OSError:
            pass  # changing speed can drop the link at once
    time.sleep(3)
    with Mic() as mic:
        print("speed now:", (Path(mic.found.path) / "speed").read_text().strip(), "Mbit/s")
