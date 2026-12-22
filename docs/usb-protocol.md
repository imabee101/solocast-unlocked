# USB commands

The chip answers vendor requests on the control endpoint, both in the normal firmware and in the loader. No driver has to be
detached, and audio keeps running. `tools/solocast/usb.py` implements all of this in about 200 lines.

Reading uses request type `C0`, writing `40`. The address goes in `wIndex`; `wValue` is 0 unless noted.

| Request | Direction | Where | What it does |
|---|---|---|---|
| `20`, `wValue` = 6 | out, no data | both | Go to the loader. The device leaves the bus and returns |
| `22` | out, no data | both | Restart |
| `23` | in | normal firmware | Read internal RAM |
| `25` | in | both | Read registers and external RAM (the 8051's XDATA space) |
| `24` | out | both | Write registers and external RAM. **Can hang the device until it is replugged** |
| `26` | in | both | Read program memory |
| `2D` | in, 3 bytes | loader | Flash chip ID. The last two bytes are `EF 05` |
| `2E` | in | loader | Read flash |
| `2F` | out | loader | Program flash, at most 256 bytes and within one page. Can only turn ones into zeros |
| `30` / `31` | in / out, 1 byte | loader | Read / write the flash status register |
| `32` | out, no data | loader | Erase the whole flash |

## Loader states

| USB ID | `C2A8` | When |
|---|---|---|
| `0bda:4042` | `00` | After request `20`. Flash commands work |
| `0bda:4030` | `10` | After a start without a valid image. Send request `20` once to get the plain state |

## Write protection

The flash is locked by its status register (`8C`) and by a protection pin. To unlock: set bit 0 of `FEC0` and of `FEC6`, then
write status `00`. To lock again: status `8C`, then put both registers back. If the pin is not released, erase and program
commands are accepted and silently do nothing. That is why the flasher reads everything back.

## Starting an image without its marker

From the loader, with register writes only. Gone after the next restart, which is exactly what makes it useful for a trial:

`FE96=10`, `FEB8=82`, `FED0 |= 0F`, `FE9A=EF`, `FE9B=05`, `FEBA=00`, `FF41=80`, and last `FFB7=C8`.
