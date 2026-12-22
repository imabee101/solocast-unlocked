#!/bin/bash
# Removes what driver/install.sh added for the current user. The firmware in the microphone stays.
set -euo pipefail
# shellcheck source=driver/common.sh
. "$(dirname "$0")/common.sh"

rm -f "$RULE" "$REFERENCE" "$SERVICE"
systemctl --user daemon-reload
systemctl --user restart pipewire.service wireplumber.service
echo "Removed. Still there, in case something else uses them: $PLUGIN_DIR/$LIBRARY and ~/.local/bin/apollo-voice"
echo "Without Apollo the microphone is about 12 dB quieter; raise its volume in the sound settings if needed."
