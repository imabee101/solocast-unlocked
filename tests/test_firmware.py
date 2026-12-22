"""The patches, without needing HP's image: they are assembled, simulated and applied to a synthetic one."""
import os
import unittest
from dataclasses import replace
from pathlib import Path

import fake_mic  # noqa: F401  (sets the import path)
from cpu8051 import run

from solocast import asm, build, disasm, identity, image

ME = identity.load()
CHANGES = build.changes(ME)
CODE = {c.address + i: b for c in CHANGES for i, b in enumerate(c.after)}


def stand_in() -> bytes:
    """A blank image that has exactly the stock bytes the patches expect."""
    data = bytearray(b"\xff" * image.SIZE)
    for c in CHANGES:
        data[c.address : c.address + len(c.before)] = c.before
    return bytes(data)


class Patches(unittest.TestCase):
    def test_usb_identity(self):
        for usb_id in (ME.usb_id, "abcd:ef98"):
            me = replace(ME, usb_id=usb_id)
            code = {c.address + i: b for c in build.changes(me) for i, b in enumerate(c.after)}
            code[0x3924 + 14] = 0x22
            x = {}
            run(code, 0x3924, x, a=0, dptr=0xC11A)
            self.assertEqual(bytes(x[0xC11A + i] for i in range(5)).hex(), "01" + usb_id.replace(":", ""))
            self.assertEqual(x[0xC5F0], 1)

    def test_audio_start(self):
        x = {0xD285: 0x02, 0xD282: 0x00}
        run(CODE, 0x4B8F, x)
        self.assertEqual(x, {0xD285: 0x02, 0xD282: 0x02})

    def test_packet_interval(self):
        code = dict(CODE)
        code[0x85A8 + 19] = 0x22
        for high_speed, endpoint, asked, live, want in (
            (0, 0x81, 4, 1, 1), (0, 0x82, 7, 1, 1),  # full speed: always 1, like stock
            (1, 0x81, 4, 1, 1), (1, 0x81, 4, 3, 3),  # high speed audio: the live setting
            (1, 0x82, 7, 1, 7), (1, 0x01, 4, 2, 4),  # high speed, other endpoints: unchanged
        ):  # fmt: skip
            with self.subTest(high_speed=high_speed, endpoint=endpoint):
                x = {0xFA01: high_speed, 0xC395: endpoint, 0xC399: asked, 0xC5F0: live}
                run(code, 0x85A8, x)
                self.assertEqual(x[0xC3AA], want)

    def test_volume_maximum_is_12_db(self):
        self.assertEqual((CODE[0x3A44], CODE[0x3A48]), (0x0C, 0x00))

    def test_apply_and_revert(self):
        custom = build.apply(stand_in(), CHANGES)
        self.assertNotEqual(custom, stand_in())
        self.assertEqual(build.revert(custom, CHANGES), stand_in())
        self.assertEqual(custom[image.PRODUCT_AT :][:15].rstrip(b"\0").decode(), ME.product)

    def test_a_different_image_is_refused(self):
        other = bytearray(stand_in())
        other[0x4B90] ^= 1
        with self.assertRaisesRegex(image.ImageError, "4B8F"):
            build.apply(bytes(other), CHANGES)
        with self.assertRaisesRegex(image.ImageError, "not HP's stock"):
            build.build(stand_in(), ME)

    @unittest.skipUnless(os.environ.get("SOLOCAST_STOCK"), "set SOLOCAST_STOCK=stock.bin to test the real build")
    def test_real_build(self):
        stock = Path(os.environ["SOLOCAST_STOCK"]).read_bytes()
        custom = build.build(stock, ME)
        self.assertEqual(build.check(custom, ME), f"{ME.product} {ME.version}")
        released = (identity.ROOT / "firmware" / "release.sha256").read_text().split()[0]
        self.assertEqual(image.sha256(custom), released, "update firmware/release.sha256 when you release")


class Assembler(unittest.TestCase):
    def test_every_instruction_survives_the_disassembler(self):
        source = ".free 100h\nstart: " + "\n".join(
            [k + ("start" if k[-1] != "#" else "12h") if kind in ("r",) else k + (" 1234h" if k[-1] != "#" else "12h") if kind else k
             for k, (_, kind) in asm.ENCODE.items() if kind != "r"]
        ) + "\n" + "\n".join(f"{k} start" for k, (_, kind) in asm.ENCODE.items() if kind == "r") + "\njnb acc.0,start\njb acc.7,start"  # fmt: skip
        code = asm.assemble(source, {})[0].code
        text = [t for _, _, t in disasm.listing(bytes(0x100) + code, 0x100)]
        self.assertEqual(len(text), len(asm.ENCODE) + 2)
        self.assertNotIn("??", " ".join(text))
        self.assertEqual(text[-1], "JB A.7,0100")

    def test_mistakes_are_errors(self):
        for source in (
            "nop", ".free 0h\nmov a,#100h", ".free 0h\njz nowhere", ".free 0h\nfoo", '.patch 0h "00"\nljmp 1h',
            ".free 0h\nx: nop\nx: nop", ".free 0h\nsjmp 200h", ".free zz",
        ):  # fmt: skip
            with self.subTest(source), self.assertRaises(asm.AsmError):
                asm.assemble(source, {})


class Names(unittest.TestCase):
    def test_limits(self):
        for bad in ({"product": "Sixteen letters!"}, {"vendor": "Eight888"}, {"usb_id": "1209:1"}, {"version": "5.0"}, {"product": ""}):
            with self.subTest(bad), self.assertRaises(ValueError):
                replace(ME, **bad)


if __name__ == "__main__":
    unittest.main()
