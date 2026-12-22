# Hardware

What is inside a HyperX SoloCast (HP version, USB `03f0:078b`, firmware 4112), as far as it could be learned from the outside.

| Part | What is known |
|---|---|
| Chip | Realtek ALC4042: USB, audio converter and an 8051 processor in one |
| Program storage | 64 KB Winbond flash (ID `EF 05`), write protected by a pin the chip controls itself |
| Permanent loader | In the chip, not in the flash. Cannot be erased. See [flashing.md](flashing.md) |
| Audio out | 44.1, 48 and 96 kHz; 16 or 24 bit; two channels that are always identical |
| USB | The chip can do high speed (480 Mbit/s). Stock forces full speed (12 Mbit/s) |

```mermaid
flowchart LR
  capsule[Capsule] --> adc[Converter] --> cut[Low cut<br>D282] --> boost[Boost<br>D285] --> gain[Volume<br>D283] --> usb[USB]
  cpu[8051 processor] -. sets registers only .-> cut & boost & gain
```

The order of the three middle blocks is not known. They are all digital.

## What that means for the sound

**The processor never touches the sound.** Hardware moves the samples from the converter to USB. The 8051 only sets registers.
So noise removal or compression cannot run inside the microphone, whatever the firmware does. That is why the processing is
in the driver.

**The converter's noise cannot be tuned away.** Every register that looked like an analog or converter setting was tested,
including the values HP uses in a newer SoloCast firmware. None lowered the noise. See [measurements.md](measurements.md).

**Left and right are the same signal,** so averaging them gains nothing.

**24 bit at 48 kHz is already everything the converter has.** 96 kHz showed no lower noise in the audible range. A special
format or codec could only add delay.
