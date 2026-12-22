# Flashing and recovery

## The short version

```bash
sudo ./solocast read stock.bin                              # once, from the unmodified microphone
./solocast build stock.bin
sudo ./solocast write  build/apollo-solocast-50.05.bin      # erases, writes, compares, starts it once
sudo ./solocast selftest                                    # about a minute; keep the room normal, not silent
sudo ./solocast commit build/apollo-solocast-50.05.bin      # makes it permanent
```

Keep `stock.bin` somewhere safe. Every `write` also saves what was in the microphone to `backups/`.

**Going back to stock** is the same process with the stock image. It was done on the real microphone, there and back:

```bash
sudo ./solocast write stock.bin
sudo ./solocast commit stock.bin
```

## Why it is hard to break

The chip has a small loader that is not in the flash, so nothing can erase it. At every start it looks at one byte, `F000`.
If it is `55`, the loader starts the image. If not, the loader stays and waits for commands over USB.

So the rule is simple: **that byte is only right while a complete, checked image is present.**

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Running
  Running --> Cleared: write: clear the marker
  Cleared --> Blank: erase, check
  Blank --> Written: write everything else, compare
  Written --> Trial: start once by hand
  Trial --> Permanent: commit: compare, write the marker
  Cleared --> Loader: power lost
  Blank --> Loader: power lost
  Written --> Loader: power lost
  Trial --> Loader: power lost
  Loader --> Cleared: write again
```

| Step | What could go wrong | Why it is safe |
|---|---|---|
| Clear the marker first | Power fails during the erase that follows | A half-erased chip can no longer look valid |
| Erase, then restart | The loader does not behave as expected on this chip | It shows here, before anything new is written |
| Write without the marker, compare all 65536 bytes | A bad flash cell, a bad cable | The marker is never written, the loader stays in control |
| Start once by hand | The new image hangs | Replug: there is no marker, so the loader is back |
| Commit | Power fails during the last byte | The marker is not `55`, the loader is back |

`tests/test_flash.py` runs the real flasher against a simulated microphone and cuts the power at every step that changes
something, 40 times during the erase alone. It must always be able to recover.

What this does **not** cover: an image that starts, passes the self-test, and later stops answering USB commands. Then the
loader cannot be reached with software. That is why `selftest` comes before `commit`, and why the patches stay away from the
USB code that handles commands. The only way out would be programming the flash chip directly.

## If something stops

Unplug the microphone, plug it in again, and look:

```bash
sudo ./solocast status
```

| Answer | Meaning | Do |
|---|---|---|
| `loader` | The marker is not there. Normal after an interrupted `write` | Run `write` again, with any valid image |
| `custom` or `stock` | It runs normally | Nothing, or start again |
| `microphone not found` | Not on USB | Try another port or cable, without a hub |

## Requirements

- Linux and Python 3.10 or newer. `selftest` also needs numpy, a C compiler and the ALSA headers.
- A SoloCast with USB ID `03f0:078b` and firmware **4112**. Check with `lsusb -v -d 03f0:078b | grep bcdDevice`: it shows `41.12`.
  With an older version, update it first with HP's own updater.
- The Kingston version (`0951:170f`) and other HyperX microphones have different firmware. The tools do not touch them.
