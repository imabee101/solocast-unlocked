# Development

## Where things are

| Folder | What | Language |
|---|---|---|
| [`firmware/`](../firmware) | The patches, the microphone's name and ID, and the hash of the release | 8051 assembly |
| [`driver/`](../driver) | PipeWire and WirePlumber settings, installer, uninstaller | Shell |
| [`dsp/`](../dsp) | Apollo, the voice processing: a library, plugins and a program | Rust, no dependencies |
| [`tools/`](../tools) | `./solocast`: assembler, builder, flasher, self-test, measurements | Python, plus two small C files |
| [`tests/`](../tests) | Tests for all of the above except `dsp/`, which has its own | Python |
| [`docs/`](.) | What you are reading | |

`dsp/` is the same code as [audio-rs](https://github.com/imabee101/audio-rs), which is for people without this microphone. When you change
the processing here, copy `src/`, `tests/`, `examples/` and the two `Cargo` files there as well.

`tools/solocast`, from the bottom up:

| File | Job |
|---|---|
| `identity.py` | Reads `firmware/identity.json` and derives every name from it |
| `asm.py`, `disasm.py` | Assembler for the patches, disassembler for everything |
| `image.py`, `build.py` | What an image looks like; stock to custom and back |
| `usb.py` | Finding the microphone, vendor requests, the list of safe registers |
| `flash.py` | The fail-safe flashing order. Read [flashing.md](flashing.md) before changing it |
| `audio.py`, `measure.py`, `selftest.py` | Recording and measuring. These need numpy |
| `cli.py` | The commands |

## Set up

| System | Command |
|---|---|
| Arch | `sudo pacman -S --needed base-devel rustup python-numpy alsa-lib pipewire pipewire-pulse wireplumber rtkit` |
| Debian, Ubuntu | `sudo apt install build-essential python3-numpy libasound2-dev pipewire pipewire-pulse wireplumber rtkit pulseaudio-utils`, and Rust from [rustup.rs](https://rustup.rs) |
| Fedora | `sudo dnf install gcc make rustup python3-numpy alsa-lib-devel pipewire pipewire-pulseaudio wireplumber rtkit pulseaudio-utils` |

This was developed on an Arch-based system. The other two lines are untested. Use the current stable Rust: `rustup update stable`.

## Test

```bash
make test                      # everything that needs no microphone
make test STOCK=stock.bin      # also builds the real image and compares its hash with the release
sudo ./solocast selftest       # the firmware on a real microphone
./solocast stress              # the driver under full CPU load
```

## Rules that keep this safe

1. The start marker `F000` is written last and cleared first. Nothing else may touch it.
2. `flash.py` reads back everything it writes. An erase or a write that "succeeded" proves nothing on this chip.
3. Any change to `flash.py` needs a test in `tests/test_flash.py` that fails without it.
4. New register writes start live with `reg`, get measured with `abtest`, and only then go into `patches.asm`.
5. No vendor images, dumps or listings in the repository. `.gitignore` helps, but check.

## Measure before believing

Room noise changes by several dB from one second to the next, so a single before/after comparison means nothing. `abtest`
switches back and forth and compares neighbours in time. Even then, repeat anything under about 1 dB.

A change that lowers the noise often lowers the voice just as much. Check both.

## Change the sound

Work in `dsp/` and compare a recording:

```bash
cd dsp && cargo build --release && cd ..
dsp/target/release/apollo-voice process voice.wav after.wav --float32
./solocast compare before.wav after.wav voice.wav
cd dsp && cargo run --release --example blocktime    # the slowest block decides whether it works live
```

Then `make driver` installs it. Never copy a new library over the installed one while it is in use: the installer
renames it into place, because overwriting a loaded library can crash the sound server.

## Release

1. Raise `version` in `firmware/identity.json` (firmware) or `dsp/Cargo.toml` (processing).
2. `make test STOCK=stock.bin`. If the firmware changed, put the new hash in `firmware/release.sha256`.
3. `make flash STOCK=stock.bin`, then `make commit STOCK=stock.bin`, then unplug and replug the microphone.
4. `make driver`, then `./solocast stress` and `sudo ./solocast delay`.
5. Update `CHANGELOG.md`, and the numbers in the docs if they moved.
