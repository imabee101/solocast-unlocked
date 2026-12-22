# Firmware

The custom firmware is HP's stock 4112 image with 131 bytes changed. This page explains each change.
The source is [`firmware/patches.asm`](../firmware/patches.asm), real 8051 assembly with comments.

## What changes

| Where | Stock | Custom | Why |
|---|---|---|---|
| Digital boost, `D285` | about +10 dB, always on | off | It adds no detail, only an earlier clipping point. The driver adds the level back in floating point, where it cannot clip |
| Low cut, `D282` | off | gentle | Removes rumble below the voice before it uses up any range |
| Volume range | −17.6 to +4.5 dB | −17.6 to +12 dB | Without the driver, any system can still reach the stock loudness |
| Name and USB ID | HyperX SoloCast, `03f0:078b` | Apollo SoloCast, `1209:0001` | No system loads the vendor's driver and no vendor updater overwrites it |
| Packet interval | from a fixed setting | from the real USB speed | Lets high speed be tried without a different image |

What was measured and deliberately left alone is in [measurements.md](measurements.md).

## How a build works

```mermaid
flowchart LR
  stock[stock.bin<br>read from your mic] --> check{SHA-256<br>is stock 4112?}
  asm[patches.asm] --> assembler --> build
  id[identity.json] --> assembler
  check -- yes --> build[apply changes<br>old bytes must match] --> image[build/apollo-solocast-VERSION.bin]
  check -- no --> stop[refused]
```

```bash
./solocast build stock.bin
```

The build is repeatable: the same stock image and sources give the same bytes. `firmware/release.sha256` holds the hash of the
released version, and the tests compare against it when you run `make test STOCK=stock.bin`.

`write` and `commit` do the reverse check. They undo all changes in memory and only accept the image if what remains is
exactly HP's stock 4112.

## Making your own changes

**A name, ID or version:** edit `firmware/identity.json`. The maker can have 7 characters and the product 15, because they replace
the stock text in place. If you change the USB ID of a microphone that already runs custom firmware, tell the tools the old one
for the next `write`: `sudo SOLOCAST_ID=1209:0001 ./solocast write ...`.

**A register at start-up:** try it first without flashing, using `sudo ./solocast reg D282=04`. It is gone after a restart. If it
helps, add it to `audio_start` in `patches.asm`.

**New code:**

1. Find the place in your own image: `./solocast disasm stock.bin 4B80 4BA0`.
2. Add a `.patch` with the bytes that are there now. If the new code does not fit, jump to a `.free` section.
3. Add a test to `tests/test_firmware.py`. The simulator in `tests/cpu8051.py` runs your code without a microphone.
4. Raise the version in `identity.json`, then build, `write`, `selftest` and `commit`.
5. For a release, put the new hash in `firmware/release.sha256` and a line in `CHANGELOG.md`.

Unused flash: `AD82`–`AFFF`, `DD3A`–`EFFF` (used so far: `DD40`–`DDA3`) and `F00F`–`FFFF`.
Never touch `F000`–`F001`: that is the start marker, and the build refuses it.

The assembler knows only the instructions the patches use. To add one, extend `ENCODE` in `tools/solocast/asm.py` and the
simulator. The disassembler knows all of them.
