# Measurements

Everything here was measured on one microphone and one computer: 24 CPU threads, Linux 7.3, PipeWire 1.6, December 2026. The commands are in this
repository, so you can check them on yours.

## Delay

How: mute the signal inside the microphone (`D284`) and time when the silence arrives at the reader. `sudo ./solocast delay`

| Path | Delay |
|---|---|
| Inside the microphone to raw ALSA, 1 ms transfers | about 1.0–1.5 ms |
| To an app, no processing: default-style setup (512 block) | 11.2–12.8 ms |
| To an app, no processing: 128 block, headroom 64 | 3.3–3.9 ms |
| To an app, no processing: **64 block, 1 ms transfers, headroom 48** | **2.6 ms** |
| Same, with a separate empty processing chain (at 128) | +2.5 ms |
| Same, with the processing inside the node (at 128) | no measurable difference |
| **To an app, all Apollo processing on** | **12.8–13.1 ms** |

Apollo itself, at 48 kHz:

| Stage | Before | Now | How |
|---|---|---|---|
| Noise removal | 10.6 ms | 2.6 ms | It still analyses 512 samples at the same rhythm. Only the output window became short |
| Voice depth | 10.3 ms | 4.7 ms | It joins the waveform as soon as a clean cycle fits, instead of waiting for the worst case |
| Limiter | 1.5 ms | 1.5 ms | Unchanged |
| **Total** | **22.5 ms** | **8.8 ms** | |

## Did the sound change?

How: the same voice recording through both versions. `./solocast compare before.wav after.wav voice.wav`

- Speech, 90 Hz to 14 kHz: within 0.3 dB in every band. Below and above that: within 0.4 dB.
- Loudness: −17.66 before, −17.73 LUFS now. Peaks at the same ceiling.
- Pauses: within 0.6 dB, except 1.8 dB quieter between 400 Hz and 1 kHz.
- Noise removal with added noise, compared with the clean voice: 0.6 and 0.1 dB better in no and light noise, 0.5 dB worse in heavy noise.
- CPU: about 3% of one core. The slowest 64-sample block took 0.07 ms of the 1.33 ms available.

These numbers say the two versions are close. They come from one 15-second recording and are not a listening test.

## Keeping up

How: every CPU thread busy, one app recording and one playing. `./solocast stress` counts errors, `sudo ./solocast margins` records how late
everything is.

| | Typical | 99.99% | Worst |
|---|---|---|---|
| The reader wakes up late by | 0.1 samples | 9.5 | 18.3 (0.4 ms) |
| USB audio is behind by (0–48 is normal) | 24 samples | 52 | 62 (1.3 ms) |

- Final settings, 48 s of full load while 7,000 namespaces were created and removed, as container starts do: 0 errors, no audio missing.
- **One earlier 40-second run with the same settings had 14 errors**, about when other software was starting containers. It could not be repeated
  in later runs. The cause is not known for certain.
- Without realtime priority, short blocks gave about one error per second.
- A 32-sample block was only tried without load. A headroom of 32 gave one error in 20 s once and none another time.

## Things that did not help

Worth knowing before you try them again.

| Tried | Result |
|---|---|
| High-speed USB, 125 µs packets | 0.6 ms less delay, but the link dropped by itself twice in 20 minutes. Off. Another port or cable was not tried |
| 96 kHz | No lower noise in the audible range |
| 15 converter settings from HP's newer firmware | No lower noise. One removes the low end of the voice |
| Clock registers | Nothing. One looked good until 114 pairs averaged it away |
| Averaging left and right | They are the same signal |
| A custom format or codec | 24 bit already holds everything the converter gives. A codec only adds delay |
| Processing inside the microphone | Its processor never touches the samples |
| 128 block with 1 ms transfers | No faster than with 128 transfers |

## Speaker sound in the microphone

With playback at −18 dBFS on the development setup, nothing traceable reached the microphone, with speaker removal on or off. So its removal could not be
tested there on real sound. Its unit tests pass.

## Unplugging

After a real unplug and replug, 50.05 starts by itself with the right name, boost off, low cut on and the volume at 0 dB. The driver
picks it up again without help.

## Not tested

Suspend, very loud speech, Windows, macOS, a second microphone.

## Traps

- **Single comparisons.** Room noise moves by several dB within a second. Use `abtest`, which alternates and compares neighbours.
- **"Lost" samples.** Timing can look like 24 or 48 samples went missing. That is one USB transfer more or less at the moment of reading. The packet logs showed no gap.
- **`pw-record` under load.** It handles audio in its main thread, without realtime priority, and fails by itself. Use a Pulse client.
- **Buffered output.** Piping `pw-record` adds several milliseconds unless its output is unbuffered.
