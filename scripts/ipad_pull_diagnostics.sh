#!/usr/bin/env bash
# Pull private field diagnostics from a paired iPad over USB or the local network.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
if [ -f .ipad-install.env ]; then
  # shellcheck source=/dev/null
  . ./.ipad-install.env
fi
export HOTSPOT_DEVICE="${HOTSPOT_DEVICE:-}"
export HOTSPOT_BUNDLE_ID="${HOTSPOT_BUNDLE_ID:-cz.hackfjfi.hotspotar}"
umask 077
exec python3 "$root/scripts/ipad_diagnostics.py" "$@"
