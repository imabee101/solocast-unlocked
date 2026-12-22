# Registers

There is no public documentation for these. The meanings come from reading the code and from measuring. "Seen" means the
effect was measured on a real microphone.

Read and set them live with `sudo ./solocast reg D283` and `sudo ./solocast reg D283=2F`. Changes are gone after a restart. The tool only
writes to `D270`–`D28F` and `D500`–`D7FF`: outside that, a wrong value can hang the microphone until it is replugged.

## The ones that matter

| Register | What it does | Values | Seen |
|---|---|---|---|
| `D283` | Volume, digital | `2F` = 0 dB, one step = 0.375 dB. This is what the system's volume control sets | yes |
| `D285` bits 4–5 | Digital boost, about 10 dB per step | stock `12`, custom `02` (off) | yes |
| `D282` | Low cut | `00` off (stock), `02` gentle (custom), `04` reaches about 100 Hz, `06` too much for voice | yes |
| `D284` bit 0 | Mute, digital, acts at once | the delay measurement uses it | yes |
| `D621` bit 3, `D668` bit 4 | Clearing one cuts the signal further up, with a click that fades over 30 ms | keep set | yes |

## USB speed

| Address | What it does |
|---|---|
| `C113` | 0 = force full speed (stock) |
| `FA00` bit 6, `FA11` bit 6 | Set to force full speed |
| `FA01` bit 0 | 1 while high speed is active |
| `C395`, `C399`, `C3AA` | Endpoint address, wanted interval and used interval while descriptors are built |
| `C5F0` | Not used by stock. The custom firmware keeps the high-speed audio interval here: 1 = 125 µs to 4 = 1 ms |

## Tested, without a benefit

- **Converter settings from HP's newer firmware** (098B): `D592`, `D61B`, `D621`, `D624`, `D628`, `D629`, `D63B`, `D66A`, `D66B`, `D758`, `D75A`: no change
  above the measuring error. `D5C7`, `D6A0`, `D6A7` and `D6AD` do not accept the other value on this chip. `D751=E5` removes the low end of the voice.
- **Clock registers** `D5B0`–`D5CF`, single bits: nothing. One looked promising until 114 pairs averaged it away.
- **Analog and converter registers**, single bits: nothing lowered the noise.
- `D500`–`D53F` and `D720`–`D73F` look like a dynamics processor. No single bit in `D500`–`D51F` had a clear effect. Not explored further.

To test something yourself: `sudo ./solocast abtest D592=60 --pairs 20`.
