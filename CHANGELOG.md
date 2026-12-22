# Changelog

Firmware, voice processing and driver have their own versions, because they change at different times.

## 2026-12-21

First release as one repository.

**Firmware 50.05**
- Digital boost off, gentle low cut on, volume range up to +12 dB, own name and USB ID.
- All changes are assembly source now. The USB ID can be set to any value in `firmware/identity.json`.

**Voice processing 1.2.0**
- Delay down from 22.5 to 8.8 ms with the same sound: a short output window in the noise stage, and earlier, cleaner joins in the voice
  depth stage.
- New example `blocktime`, which shows the slowest block instead of the average.

**Driver**
- The processing runs inside the microphone's own PipeWire node instead of a separate chain.
- Short blocks and small USB transfers, made safe by realtime priority.
- With headphones, playback stays on its own clock.

**Tools**
- One command, `./solocast`, to build, flash, test and measure.
- The flasher clears the start marker before it erases, so a power cut in the middle of an erase cannot leave a broken image that looks valid.
