# Troubleshooting

**Start here**

```bash
sudo ./solocast status     # is the microphone there, and what does it run?
./solocast level           # does an app get sound?
./solocast stress          # is the audio path keeping up?
```

| Problem | Likely reason | Do |
|---|---|---|
| `status` says `loader` | A `write` was interrupted, or the trial image was replugged before `commit` | Run `write` again. See [flashing.md](flashing.md#if-something-stops) |
| `microphone not found` | Not on USB, or its ID was changed in `identity.json` | Another port or cable. For a changed ID: `SOLOCAST_ID=old:id` before the command |
| Crackling under load | No realtime priority | Install `rtkit`, then log out and in. Check: `ps -eLo cls,rtprio,comm \| grep data-loop` should show `RR` |
| Crackling anyway | This computer needs a bigger margin | `sudo ./solocast margins` shows what is safe. [How to set it](driver.md#another-computer-other-values) |
| Very quiet, unprocessed sound | The Apollo plugin did not load | `journalctl --user -u pipewire -b \| grep -i filter-graph`. Run `make driver` again |
| Voice sounds processed twice | The app has its own noise removal, or an old Apollo service is running | Turn off noise removal and automatic gain in the app. `systemctl --user disable --now apollo-voice` |
| Others hear your speakers | Apollo is set to headphones | `apollo-voice listening auto`, then `driver/install.sh` |
| An app does not list the microphone | It remembers the old name | Choose "Apollo SoloCast", or restart the app |
| Too quiet or too loud after changing the volume | The driver expects 0 dB inside the microphone | `driver/install.sh` sets it again |
| `selftest` finds no card | PipeWire still has the microphone, or the custom image is not running | Close apps that use it and check `status` |

**Take everything back**

```bash
driver/uninstall.sh                                               # the Linux side
sudo ./solocast write stock.bin && sudo ./solocast commit stock.bin     # the microphone
```
