# SoloCast Unlocked

**Custom firmware for a cheap USB microphone, and a Linux driver that runs a broadcast voice chain inside its audio node.
From your voice to your app in about 13 ms, everything included.**

[![test](https://github.com/imabee101/solocast-unlocked/actions/workflows/test.yml/badge.svg)](https://github.com/imabee101/solocast-unlocked/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![The path from capsule to app](docs/stack.svg)

Inside a HyperX SoloCast sits a small 8051 processor running 64 KB of code. That code adds a fixed digital boost, which uses up
headroom and improves nothing, and it leaves the microphone's own low cut switched off. No setting on the PC can change that.

So this project changes the code. Then it does the rest on the PC, where there is real computing power: noise removal, leveling, compression and
limiting, inside the microphone's own Linux audio node. Apps just see one good microphone, called **Apollo SoloCast**.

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

## How the microphone was opened up

- **It answers questions.** The chip accepts USB commands that read and write its registers while it runs. So every idea could be tried live and
  undone by a restart, long before anything was flashed. [The commands](docs/usb-protocol.md)
- **The first erase did nothing.** The chip said yes and changed nothing: a write-protect pin it controls itself was still on. That is why the
  flasher here never trusts an answer and reads everything back.
- **It has a way home.** One byte decides if the chip starts its firmware or waits in a loader that cannot be erased. By writing that byte last,
  and clearing it first, a failed flash becomes a retry. [How that works](docs/flashing.md)
- **The tests pull the plug.** The real flasher runs against a simulated microphone that loses power at every step that changes something.
- **Dead ends are written down.** High-speed USB, 96 kHz, a custom format, and the settings from HP's newer firmware all sounded promising.
  None survived measuring. [What did not help](docs/measurements.md#things-that-did-not-help)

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
git clone https://github.com/imabee101/solocast-unlocked.git && cd solocast-unlocked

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
| Any microphone, any system | [audio-rs](https://github.com/imabee101/audio-rs): the voice processing alone, as a VST3, CLAP or LADSPA plugin, or as a program for files |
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
