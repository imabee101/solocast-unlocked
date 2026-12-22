# Driver

The "driver" is not a kernel module. The microphone is a standard USB audio device and Linux's own kernel driver handles it well. What this
folder adds is how PipeWire, the sound server, uses it. `driver/install.sh` writes three small files into your home folder and nothing
into the system.

| Installed file | Job |
|---|---|
| `wireplumber.conf.d/51-apollo-solocast.conf` | Capture settings, and Apollo inside the microphone's node |
| `pipewire.conf.d/60-apollo-reference.conf` | Lets Apollo hear the speakers. Left out if you set Apollo to `headphones` |
| `pipewire.service.d/apollo.conf` | Lets PipeWire find the Apollo plugin |

## Why not a kernel module?

It would sound the same and could not be faster in any way that matters: what is left on the PC side is 1 ms of USB timing and one short
block. But a bug in it could crash the whole computer, and every kernel update could break it.

## The path

```mermaid
flowchart LR
  mic[Microphone] -- "1 ms USB transfers" --> alsa[Kernel driver]
  subgraph node[One PipeWire node: Apollo SoloCast]
    alsa --> gain["Gain × 4.097"] --> apollo[Apollo]
  end
  apollo --> a1[Call] & a2[Recorder] & a3[Browser]
  speakers[Speaker output] -. "only listened to, never mixed in" .-> apollo
```

A separate processing chain, the usual way to do this, hands the sound over one block later. Inside the node, processing adds no block at
all. It also means one microphone in the list of every app, instead of a raw and a processed one.

## Every setting, and why

| Setting | Value | Reason |
|---|---|---|
| `node.latency` | 64 samples, 1.3 ms | Works because the audio threads have realtime priority. It also matches the step Apollo's noise stage works in, so every block costs about the same |
| `api.alsa.period-size` | 48 | Makes the kernel hand over every 1 ms USB transfer at once instead of bundling them. It does not need to equal the block |
| `api.alsa.headroom` | 48 samples, 1 ms | The safety margin. Under full load, audio was at most 14 samples later than its normal rhythm |
| `api.alsa.disable-batch` | on | PipeWire adds a large extra margin for USB devices by default. The measurements show it is not needed here |
| `audio.format`, `audio.rate` | 24 bit, 48 kHz | Everything the converter has, and no resampling |
| `Mult = 4.097` | +12.25 dB | The level the firmware no longer adds, given back in floating point, where it cannot clip |
| volume `41700` | 0 dB inside the microphone | Raw value for register `D283` = `2F` |
| `priority.session`, `priority.driver` | 2600 | Makes this the default microphone, and its clock the one that leads |
| `session.suspend-timeout-seconds` | 0 | The node does not go to sleep between uses |

## Realtime priority

This is the one setting outside this repository that matters most. On the development computer `rtkit` was not installed, so PipeWire asked for
realtime priority, was refused, and carried on without it. Everything seemed fine until the computer was busy. Check yours while the microphone is
in use:

```bash
ps -eLo cls,rtprio,comm | grep data-loop     # RR is good, TS is not
```

## Headphones or speakers

To subtract speaker sound, Apollo has to hear the playback on the same clock as the microphone. That ties the two together: while the microphone is
open, playback is resampled slightly to follow it. With headphones there is nothing to subtract, so the installer leaves that link out and
your music keeps its own clock.

```bash
apollo-voice listening headphones     # or: speakers, auto (default)
driver/install.sh                     # applies it
```

## Another computer, other values

One command records how late audio arrives while every CPU thread is busy, and shows which block sizes and margins would have been safe:

```bash
sudo ./solocast margins
```

Pick the smallest column of zeros and go one step to the right. Put the values in `driver/wireplumber.conf.in`, run `driver/install.sh`, and
confirm with `./solocast stress`.
