# Shared by install.sh and uninstall.sh.
# shellcheck shell=bash disable=SC2034
cd "$(dirname "$0")/.." || exit 1
[ "$(id -u)" != 0 ] || { echo "Run this as your normal user, without sudo." >&2; exit 1; }

NODE=$(./solocast name source)
CARD=$(./solocast name card)
LIBRARY=libapollo_voice.so
PLUGIN_DIR=$HOME/.local/lib/ladspa
CONFIG=${XDG_CONFIG_HOME:-$HOME/.config}
RULE=$CONFIG/wireplumber/wireplumber.conf.d/51-apollo-solocast.conf
REFERENCE=$CONFIG/pipewire/pipewire.conf.d/60-apollo-reference.conf
SERVICE=$CONFIG/systemd/user/pipewire.service.d/apollo.conf
