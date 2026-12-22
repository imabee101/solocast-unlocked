# Apollo SoloCast

**Open firmware, driver and voice processing that turn a cheap USB microphone into a broadcast chain.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![The path from capsule to app](docs/stack.svg)

The HyperX SoloCast is a small, inexpensive USB microphone. Its stock firmware adds a fixed digital boost, which uses up headroom
and improves nothing, and it leaves its own low cut switched off. This project fixes that inside the microphone, and then runs a
complete vocal chain inside the microphone's own Linux audio node. Apps just see one good microphone.

## What you get

- **About 13 ms from microphone to app, with everything on.** Noise removal, leveling, compression, tone and limiting included.
- **About 12 dB more headroom inside the microphone.** The stock boost is off. The level comes back later, in floating point.
- **A steady, quiet background.** Fans and hiss drop by 17 dB and stay there, without pumping around your words.
- **Even level and a full sound.** Lean in, lean back, whisper: it follows. There are no knobs to set.
- **It keeps up.** No audio errors in the final test: 48 seconds with all 24 CPU threads busy.
- **A way back.** The flasher checks every byte and cannot erase the microphone's loader. Stock firmware goes back on with two commands.

## Measured, not promised

| | Stock microphone, usual setup | This project |
|---|---|---|
| Microphone to app, no processing | 11–13 ms | **2.6 ms** |
| Voice processing alone (calculated) | 22.5 ms | **8.8 ms** |
| Microphone to app, all processing on | about 35 ms (added up, not measured) | **13 ms** (measured) |
| Digital boost inside the microphone | +10 dB, always on | off |
| Audio errors, all 24 CPU threads busy | about 1 per second, at 128-sample blocks | 0 in the final 48-second test |

"Usual setup" is where this project started: the same microphone and voice processing on the same computer, with default settings and a
separate processing chain. Methods, and everything that did *not* help: [docs/measurements.md](docs/measurements.md).

**What it does not do:** the microphone's own converter noise is unchanged. Every register that looked like it could matter was tried, and none lowered it. The
background gets quieter in the processing, not in the hardware.

## Before you start

You need all of these:

- A **HyperX SoloCast, HP version**: `lsusb` shows `03f0:078b`. The older Kingston one (`0951:170f`) does **not** work.
- Stock firmware **4112**. [How to check](docs/flashing.md#requirements)
- **Linux with PipeWire** and WirePlumber, and `rtkit` for realtime priority.
- Python 3.10+, and [Rust](https://rustup.rs) for the voice processing. [Packages per system](docs/development.md#set-up)

> [!WARNING]
> Flashing firmware is at your own risk and probably ends the warranty. The process is built to be undone and was tested on one
> microphone. Read [how flashing works](docs/flashing.md) first. It takes five minutes.

No firmware is included here, because it belongs to HP. You read it from your own microphone, and the build changes 131 bytes.

## Install

```bash
git clone <this repository> apollo-solocast && cd apollo-solocast

# 1. Save the original firmware. Keep this file.
sudo ./solocast read stock.bin

# 2. Build, write and test. Not permanent yet: unplugging undoes it.
make flash STOCK=stock.bin

# 3. All tests passed? Make it permanent.
make commit STOCK=stock.bin

# 4. Install the driver and the voice processing for your user.
make driver
```

Choose **Apollo SoloCast** in your apps. Turn off their own noise suppression, echo cancellation and automatic gain, so your voice is not
processed twice.

Using headphones or speakers? Apollo finds out by itself. If you always use headphones, tell it, and your music stays completely separate from the
microphone:

```bash
apollo-voice listening headphones && driver/install.sh
```

**To undo everything:** `driver/uninstall.sh`, then `write` and `commit` with `stock.bin`. [Details](docs/flashing.md)

## Only want part of it?

| You have | Use |
|---|---|
| Any microphone, any system | [`dsp/`](dsp/README.md): the voice processing as a VST3, CLAP or LADSPA plugin, or as a program for files |
| This microphone on Windows or macOS | The firmware alone. It is a standard USB microphone. Not tested there yet |
| A different USB microphone on Linux | [`driver/`](docs/driver.md): the approach carries over, the names need changing |

## Documentation

| | |
|---|---|
| [Flashing and recovery](docs/flashing.md) | How it works, why it is hard to break, what to do if it stops |
| [Firmware](docs/firmware.md) | Every change, and how to make your own |
| [Driver](docs/driver.md) | How the sound gets to your apps, and why each setting is what it is |
| [Voice processing](dsp/README.md) | What happens to your voice, stage by stage |
| [Measurements](docs/measurements.md) | What was tested, how, and what did not work |
| [Hardware](docs/hardware.md), [registers](docs/registers.md), [USB commands](docs/usb-protocol.md) | What is known about the chip |
| [Troubleshooting](docs/troubleshooting.md) | When something is wrong |
| [Development](docs/development.md) | Layout, tests, safety rules, releases |

## Status

Working on one microphone and one computer. Not tested: Windows, macOS, other Linux distributions, suspend, and
very loud speech. [Reports are welcome](CONTRIBUTING.md).

[MIT license](LICENSE). Independent project, not affiliated with HP, HyperX or Realtek: see [NOTICE](NOTICE.md).
