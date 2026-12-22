"""What a SoloCast flash image looks like."""
import hashlib

SIZE = 0x10000
MARKER = 0xF000  # the chip's permanent loader starts the image only if this byte is 55
MARKER_VALID = 0x55
CHIP_AT, CHIP = 0x1002, bytes.fromhex("123456784042")
PRODUCT_AT, PRODUCT_STOCK = 0x0A2C, b"HyperX SoloCast"
VENDOR_AT, VENDOR_STOCK = 0x0A49, b"HP, Inc"
STOCK_VERSION = "4112"
STOCK_SHA256 = "703724434d17176eb5ccfb6182785a5c8b5115ef0d9b67d5bb96354dfe8bb9e7"


class ImageError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_stock(data: bytes) -> bool:
    return sha256(data) == STOCK_SHA256


def check_shape(data: bytes) -> None:
    """Reject anything that is not an image for this chip."""
    if len(data) != SIZE:
        raise ImageError(f"an image is {SIZE} bytes, this is {len(data)}")
    if data[MARKER : MARKER + 2] != b"\x55\xa5" or data[CHIP_AT : CHIP_AT + 6] != CHIP or data[0] != 0x02:
        raise ImageError("not a SoloCast image for the ALC4042")
