#!/bin/bash
# Installs the Linux side for the current user: the Apollo plugin and program, low-delay capture, and processing inside the
# microphone's own PipeWire node. Safe to run again. Undo with driver/uninstall.sh.
set -euo pipefail
# shellcheck source=driver/common.sh
. "$(dirname "$0")/common.sh"

BUILT=dsp/target/release/$LIBRARY
[ -f "$BUILT" ] || { echo "Build the plugin first: make dsp" >&2; exit 1; }
for tool in pipewire wireplumber pactl systemctl; do
  command -v "$tool" >/dev/null || { echo "Missing: $tool" >&2; exit 1; }
done
[ -e "$(systemctl show -P FragmentPath rtkit-daemon 2>/dev/null)" ] ||
  echo "WARNING: rtkit is not installed. Without realtime priority, these short blocks crackle under load." >&2

# Never copy over a plugin that is loaded: rename a new file into place.
mkdir -p "$PLUGIN_DIR" "$HOME/.local/bin" "$(dirname "$RULE")" "$(dirname "$REFERENCE")" "$(dirname "$SERVICE")"
put() { install -m755 "$1" "$2/.$(basename "$1").new" && mv -f "$2/.$(basename "$1").new" "$2/$(basename "$1")"; }
put "$BUILT" "$PLUGIN_DIR"
put dsp/target/release/apollo-voice "$HOME/.local/bin"

fill() {
  sed -e "s#@PLUGIN@#$PLUGIN_DIR/$LIBRARY#g" -e "s#@PLUGIN_DIR@#$PLUGIN_DIR#g" \
    -e "s#@ALSA@#$(./solocast name alsa)#g" -e "s#@PRODUCT@#$(./solocast name product)#g" "$1" >"$2"
}
fill driver/wireplumber.conf.in "$RULE"
# Removing speaker sound needs the playback on the same clock as the microphone. With headphones there is nothing to remove,
# so leave playback alone: it keeps its own clock and is not resampled while the microphone is open.
LISTENING=$(cat "$CONFIG/apollo-voice/listening" 2>/dev/null || echo auto)
if [ "$LISTENING" = headphones ]; then rm -f "$REFERENCE"; else fill driver/pipewire.conf.in "$REFERENCE"; fi
fill driver/service.conf.in "$SERVICE"

# The stand-alone Apollo service (apollo-voice install-pipewire) would process the sound a second time.
if systemctl --user is-enabled -q apollo-voice.service 2>/dev/null; then
  systemctl --user disable --now apollo-voice.service
  echo "Turned off apollo-voice.service: the microphone's node does its work now."
fi

systemctl --user daemon-reload
systemctl --user restart pipewire.service wireplumber.service

found=
for i in $(seq 40); do
  if pactl list short sources 2>/dev/null | grep -qF "$NODE"; then found=1; break; fi
  # Give WirePlumber 3 seconds to do it by itself before selecting the profile for it.
  if [ "$i" = 12 ]; then pactl set-card-profile "$CARD" input:analog-stereo 2>/dev/null || true; fi
  sleep .25
done
if [ -z "$found" ]; then
  echo "Installed, but the microphone is not connected or does not run the custom firmware."
  echo "Connect it, then run this again to set its volume and make it the default."
  exit 0
fi
sleep .5
pactl set-source-volume "$NODE" 41700 # raw value for 0 dB inside the microphone (register D283 = 2F)
pactl set-default-source "$NODE"
echo "Installed. \"$(./solocast name product)\" is the default microphone (listening: $LISTENING)."
echo "Apps that were open may need a restart. After \`apollo-voice listening ...\`, run this again."
