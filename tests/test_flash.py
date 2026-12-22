"""The flasher against a simulated microphone, including a power cut at every single step."""
import unittest

from fake_mic import FakeMic, PowerLost, synthetic_image

from solocast import flash, image, usb
from solocast.usb import DeviceError, Mic

OLD, NEW = synthetic_image(1), synthetic_image(2, b"Apollo SoloCast")
quiet = lambda *_: None  # noqa: E731


def install(fake, backups=None):
    flash.write(Mic(fake), NEW, (backups if backups is not None else []).append, quiet)
    flash.commit(Mic(fake), NEW, quiet)


class Flashing(unittest.TestCase):
    def setUp(self):
        flash._no_interrupts = lambda: None  # keep Ctrl-C working while testing

    def test_write_and_commit(self):
        fake, backups = FakeMic(OLD, [NEW]), []
        install(fake, backups)
        self.assertEqual((bytes(fake.flash), backups), (NEW, [OLD]))
        self.assertEqual(fake.status, flash.LOCKED, "write protection is back on")

    def test_write_alone_is_temporary(self):
        fake = FakeMic(OLD, [NEW])
        flash.write(Mic(fake), NEW, quiet, quiet)
        self.assertEqual(fake.mode, usb.CUSTOM)
        fake.power_on()
        self.assertEqual(fake.mode, usb.LOADER)

    def test_read_changes_nothing(self):
        fake = FakeMic(OLD)
        self.assertEqual(flash.read(Mic(fake)), OLD)
        self.assertEqual(bytes(fake.flash), OLD)
        self.assertFalse({usb.FLASH_WRITE, usb.FLASH_ERASE, usb.FLASH_WRITE_STATUS} & {r for r, _, _ in fake.log})

    def test_marker_dies_before_the_erase_and_is_written_last(self):
        fake = FakeMic(OLD, [NEW])
        install(fake)
        steps = [(r, i) for r, i, _ in fake.log if r in (usb.FLASH_WRITE, usb.FLASH_ERASE)]
        self.assertEqual(steps[0], (usb.FLASH_WRITE, image.MARKER))
        self.assertEqual(steps[1][0], usb.FLASH_ERASE)
        self.assertEqual(steps[-1], (usb.FLASH_WRITE, image.MARKER))

    def test_power_cut_at_every_step_is_recoverable(self):
        """Cut the power at every transfer that changes something and at a sample of the rest. FakeMic raises if the
        loader would ever start an incomplete image. Afterwards a second attempt must succeed."""
        probe = FakeMic(OLD, [NEW])
        changing, original = {}, probe.write
        probe.write = lambda request, *a: (changing.update({probe.transfers - 1: request}), original(request, *a))[1]
        install(probe)
        for cut in sorted({*changing, *range(0, probe.transfers, 23)}):
            # A half-finished erase is random: try many outcomes.
            for seed in range(40 if changing.get(cut) == usb.FLASH_ERASE else 1):
                with self.subTest(cut=cut, seed=seed):
                    fake = FakeMic(OLD, [NEW], power_fails_after=cut, seed=seed)
                    with self.assertRaises(PowerLost):
                        install(fake)
                    fake.power, fake.status = None, 0x8C if cut % 2 else fake.status
                    fake.power_on()  # replug: must not start half an image
                    if seed == 0:
                        install(fake)
                        self.assertEqual(bytes(fake.flash), NEW)

    def test_failed_erase_stops(self):
        fake = FakeMic(OLD, [NEW])
        fake.erase_works = False
        with self.assertRaisesRegex(DeviceError, "erase was incomplete"):
            install(fake)
        fake.power_on()
        self.assertEqual(fake.mode, usb.LOADER)

    def test_bad_flash_cell_is_caught_before_the_marker(self):
        fake = FakeMic(OLD, [NEW])
        where = next(a for a in range(0x2000, 0x3000) if NEW[a] & 1)
        fake.stuck[where] = 0xFE
        with self.assertRaisesRegex(DeviceError, "comparison failed"):
            install(fake)
        self.assertEqual(fake.flash[image.MARKER], 0xFF)

    def test_commit_refuses_a_different_image(self):
        fake = FakeMic(OLD)
        with self.assertRaisesRegex(DeviceError, "Nothing was changed"):
            flash.commit(Mic(fake), NEW, quiet)
        self.assertEqual(bytes(fake.flash), OLD)

    def test_wrong_file_is_refused_before_touching_the_mic(self):
        fake = FakeMic(OLD)
        for bad in (OLD[:-1], b"\0" * image.SIZE):
            with self.assertRaises(image.ImageError):
                flash.write(Mic(fake), bad, quiet, quiet)
        self.assertEqual(fake.log, [])

    def test_only_sound_registers_can_be_set_casually(self):
        mic = Mic(FakeMic(OLD))
        mic.set_sound_register(0xD283, 0x2F)
        for address in (0xFEC0, 0xC113, 0xD26F, 0xD800):
            with self.assertRaises(DeviceError):
                mic.set_sound_register(address, 0)


if __name__ == "__main__":
    unittest.main()
