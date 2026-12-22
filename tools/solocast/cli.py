"""Command line for the Apollo SoloCast. Run ./solocast COMMAND --help for details."""
import argparse
import os
import sys
from pathlib import Path

from . import build, disasm, flash, identity, image, usb
from .asm import AsmError
from .usb import DeviceError, Mic

ROOT = identity.ROOT
SUDO = "needs sudo"


def main(argv=None) -> int:
    me = identity.load()
    p = argparse.ArgumentParser(prog="solocast", description="Build, flash, tune and measure the Apollo SoloCast.")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name, text, *arguments):
        c = sub.add_parser(name, help=text, description=text)
        for names, options in arguments:
            c.add_argument(*names, **options)

    arg = lambda *names, **options: (names, options)  # noqa: E731
    source = arg("--source", default=me.source, help="PipeWire source (default: the microphone)")
    seconds = lambda n: arg("--seconds", type=float, default=n)  # noqa: E731
    yes = arg("--yes", action="store_true", help="do not ask")

    command("status", f"what the microphone is running ({SUDO})")
    command("read", f"save the flash chip to a file ({SUDO})", arg("file", type=Path))
    command("build", "make the custom image from a stock one", arg("stock", type=Path), arg("-o", "--output", type=Path))
    command("write", f"erase, write, compare, start once ({SUDO})", arg("image", type=Path), yes)
    command("commit", f"make a written image permanent ({SUDO})", arg("image", type=Path))
    command("selftest", f"check a running custom image before commit ({SUDO})")
    command("restart", f"restart the microphone ({SUDO})")
    command("reg", f"read or set sound registers, until the next restart ({SUDO})", arg("item", nargs="+", help="D283 or D283=2F"))
    command("level", "level an app receives", source, seconds(3))
    command("delay", f"delay from the microphone to an app ({SUDO})", arg("--raw", action="store_true", help="straight from ALSA"),
            arg("--rate", type=int, default=48000, choices=(48000, 96000), help="with --raw"), seconds(12))  # fmt: skip
    command("abtest", f"does a register change lower the noise? ({SUDO})", arg("item", nargs="+", help="D592=60"), arg("--pairs", type=int, default=12))
    command("bleed", "how much speaker sound reaches the microphone", arg("file", type=Path), source, seconds(20))
    command("compare", "two processed versions of a recording", arg("before", type=Path), arg("after", type=Path), arg("original", type=Path))
    command("stress", "count audio errors with every CPU thread busy", source, seconds(45))
    command("margins", f"which block size and headroom does this computer need? ({SUDO})", seconds(40))
    command("usb-speed", f"EXPERIMENT: full or high-speed USB until restart ({SUDO})", arg("mode", choices=("full", "high1", "high2", "high3", "high4")))
    command("disasm", "disassemble part of an image", arg("image", type=Path), arg("start"), arg("end"))
    command("name", "names the driver uses", arg("what", choices=("source", "card", "alsa", "product")))
    a = p.parse_args(argv)
    try:
        return _run(a, me) or 0
    except (DeviceError, image.ImageError, AsmError, OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


def _run(a, me) -> int | None:
    c = a.command
    if c == "status":
        with Mic() as mic:
            name = "" if mic.mode == usb.LOADER else mic.code(image.PRODUCT_AT, 15).rstrip(b"\0").decode()
            print(mic.mode, mic.found.version, name)
    elif c == "read":
        if a.file.exists():
            raise ValueError(f"{a.file} exists already")
        with Mic() as mic:
            data = flash.read(mic)
        _save(a.file, data)
        print(f"saved {a.file}: {_describe(data, me)}")
    elif c == "build":
        data = build.build(a.stock.read_bytes(), me)
        out = a.output or ROOT / "build" / f"apollo-solocast-{me.version}.bin"
        out.parent.mkdir(exist_ok=True)
        out.write_bytes(data)
        print(f"{out}\nsha256 {image.sha256(data)}")
        for change in build.changes(me):
            print(f"  {change.address:04X}  {len(change.after):3d} bytes")
    elif c == "write":
        data = a.image.read_bytes()
        kind = build.check(data, me)
        with Mic() as mic:
            print(f"microphone: {mic.mode} {mic.found.version}\nimage:      {kind}")
            if not a.yes and input("Erase the microphone and write this image? Type yes: ") != "yes":
                return 1
            flash.write(mic, data, _backup)
        print("\nRunning, but not permanent: a replug brings back the loader.")
        print(f"Next: {'' if image.is_stock(data) else 'sudo ./solocast selftest, then '}sudo ./solocast commit {a.image}")
    elif c == "commit":
        data = a.image.read_bytes()
        build.check(data, me)
        with Mic() as mic:
            flash.commit(mic, data)
    elif c == "restart":
        with Mic() as mic:
            mic.restart()
            print(mic.mode, mic.found.version)
    elif c == "reg":
        with Mic() as mic:
            for item in a.item:
                address, _, value = item.partition("=")
                if value:
                    mic.set_sound_register(int(address, 16), int(value, 16))
                print(f"{int(address, 16):04X} = {mic.register(int(address, 16)):02X}")
    elif c == "disasm":
        for at, raw, text in disasm.listing(a.image.read_bytes(), int(a.start, 16), int(a.end, 16)):
            print(f"{at:04X}  {raw.hex():8s}  {text}")
    elif c == "name":
        print({"source": me.source, "card": me.card, "alsa": me.alsa_name, "product": me.product}[a.what])
    else:
        return _measure(a)


def _measure(a) -> int | None:
    try:
        from . import measure, selftest
    except ModuleNotFoundError:
        raise DeviceError("this command needs numpy (package python-numpy or python3-numpy)") from None
    c = a.command
    if c == "selftest":
        return not selftest.run()
    if c == "stress":
        return not measure.stress(a.seconds, a.source)
    if c == "margins":
        measure.margins(a.seconds)
    elif c == "level":
        measure.level(a.source, a.seconds)
    elif c == "delay":
        measure.delay(a.raw, a.seconds, a.rate)
    elif c == "abtest":
        measure.abtest({int(k, 16): int(v, 16) for k, v in (i.split("=") for i in a.item)}, a.pairs)
    elif c == "bleed":
        measure.bleed(a.file, a.seconds, a.source)
    elif c == "compare":
        measure.compare(a.before, a.after, a.original)
    elif c == "usb-speed":
        measure.usb_speed(a.mode)


def _describe(data: bytes, me) -> str:
    try:
        return build.check(data, me)
    except image.ImageError:
        return f"unknown image, sha256 {image.sha256(data)}"


def _save(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    _give_to_user(path)


def _give_to_user(path: Path) -> None:
    """Under sudo, files should still belong to the person who ran it."""
    if "SUDO_UID" in os.environ:
        os.chown(path, int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"]))


def _backup(data: bytes) -> None:
    folder = ROOT / "backups"
    folder.mkdir(exist_ok=True)
    _give_to_user(folder)
    path = folder / f"flash-{image.sha256(data)[:12]}.bin"
    if not path.exists():
        _save(path, data)
