"""Turn the stock 4112 image into the custom one, and back."""
from dataclasses import dataclass
from pathlib import Path

from . import asm, image
from .identity import ROOT, Identity
from .image import ImageError

SOURCE = ROOT / "firmware" / "patches.asm"


@dataclass(frozen=True)
class Change:
    address: int
    before: bytes
    after: bytes


def changes(identity: Identity, source: Path = SOURCE) -> list[Change]:
    """Every byte range the custom firmware changes, from the assembly source and the identity."""
    out = [
        Change(at, old, new.encode().ljust(len(old), b"\0"))
        for at, old, new in (
            (image.PRODUCT_AT, image.PRODUCT_STOCK, identity.product),
            (image.VENDOR_AT, image.VENDOR_STOCK, identity.vendor),
        )
    ]
    for s in asm.assemble(source.read_text(), identity.symbols):
        out.append(Change(s.address, b"\xff" * len(s.code) if s.expect is None else s.expect, s.code))
    out.sort(key=lambda c: c.address)
    for a, b in zip(out, out[1:]):
        if a.address + len(a.before) > b.address:
            raise ImageError(f"changes at {a.address:04X} and {b.address:04X} overlap")
    if any(c.address <= image.MARKER + 1 and c.address + len(c.before) > image.MARKER for c in out):
        raise ImageError("a change touches the start marker")
    return out


def _swap(data: bytes, pairs) -> bytes:
    out = bytearray(data)
    for address, old, new in pairs:
        found = bytes(out[address : address + len(old)])
        if found != old:
            raise ImageError(f"{address:04X}: expected {old.hex()}, found {found.hex()}")
        out[address : address + len(old)] = new
    return bytes(out)


def apply(stock: bytes, todo: list[Change]) -> bytes:
    return _swap(stock, ((c.address, c.before, c.after) for c in todo))


def revert(custom: bytes, todo: list[Change]) -> bytes:
    return _swap(custom, ((c.address, c.after, c.before) for c in todo))


def build(stock: bytes, identity: Identity) -> bytes:
    if not image.is_stock(stock):
        raise ImageError(
            "this is not HP's stock 4112 image (SHA-256 does not match).\n"
            "Make one from an unmodified microphone with: sudo ./solocast read stock.bin"
        )
    out = apply(stock, changes(identity))
    image.check_shape(out)
    return out


def check(data: bytes, identity: Identity) -> str:
    """Accept only stock, or stock plus exactly the changes in this repository. Returns what it is."""
    image.check_shape(data)
    if image.is_stock(data):
        return "HP stock 4112"
    try:
        if image.is_stock(revert(data, changes(identity))):
            return f"{identity.product} {identity.version}"
    except ImageError:
        pass
    raise ImageError(
        "this image is neither HP stock 4112 nor stock plus the changes in this checkout. Rebuild it with: ./solocast build"
    )
