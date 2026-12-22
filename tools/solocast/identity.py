"""The name, USB ID and version the custom firmware gives the microphone (firmware/identity.json)."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "firmware" / "identity.json"


@dataclass(frozen=True)
class Identity:
    vendor: str
    product: str
    usb_id: str
    version: str

    def __post_init__(self):
        # The strings replace the stock ones in place, so they cannot be longer.
        for name, text, limit in (("vendor", self.vendor, 7), ("product", self.product, 15)):
            if not re.fullmatch(r"[ -~]+", text) or len(text) > limit:
                raise ValueError(f"{name} must be 1 to {limit} plain ASCII characters: {text!r}")
        if not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", self.usb_id):
            raise ValueError(f"usb_id must look like 1209:0001, in lower case: {self.usb_id!r}")
        if not re.fullmatch(r"\d\d\.\d\d", self.version):
            raise ValueError(f"version must look like 50.04: {self.version!r}")

    @property
    def bcd(self) -> str:
        """Version as the USB descriptor shows it: 5004."""
        return self.version.replace(".", "")

    @property
    def symbols(self) -> dict[str, int]:
        """Values patches.asm refers to by name."""
        digits = self.usb_id.replace(":", "") + self.bcd
        names = ("USB_VENDOR", "USB_PRODUCT", "VERSION")
        out = {}
        for i, name in enumerate(names):
            out[name + "_HI"] = int(digits[4 * i : 4 * i + 2], 16)
            out[name + "_LO"] = int(digits[4 * i + 2 : 4 * i + 4], 16)
        return out

    @property
    def alsa_name(self) -> str:
        """The part of the PipeWire node and card names that identifies this microphone."""
        return "usb-" + re.sub(r"[^A-Za-z0-9.]+", "_", f"{self.vendor} {self.product}")

    @property
    def source(self) -> str:
        return f"alsa_input.{self.alsa_name}-00.analog-stereo"

    @property
    def card(self) -> str:
        return f"alsa_card.{self.alsa_name}-00"


def load(path: Path = FILE) -> Identity:
    return Identity(**json.loads(path.read_text()))
