#!/usr/bin/env bash
# Build HotspotAR from a git ref (default origin/main) in a clean worktree and install it on a wired or network iPad.
# Usage: scripts/ipad_install.sh [git-ref] [--with-results] [--check] [--network-only]
# Needs Xcode, a paired iPad and HOTSPOT_TEAM (Apple development team ID), e.g. in the ignored file .ipad-install.env:
#   HOTSPOT_TEAM=ABCDE12345
#   HOTSPOT_DEVICE=<device UDID, optional; an available paired iPad is used otherwise>
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
# shellcheck source=/dev/null
[ -f .ipad-install.env ] && . ./.ipad-install.env
ref=origin/main
with_results=0
check_only=0
network_args=()
for arg in "$@"; do
  case "$arg" in
    --check) check_only=1 ;;
    --with-results) with_results=1 ;;
    --network-only) network_args=(--network-only) ;;
    --*) echo "Unknown option: $arg" >&2; exit 2 ;;
    *) ref=$arg ;;
  esac
done
if [ "$check_only" = 0 ]; then
  : "${HOTSPOT_TEAM:?Set HOTSPOT_TEAM (Apple development team ID) in .ipad-install.env or the environment}"
fi
bundle=${HOTSPOT_BUNDLE_ID:-cz.hackfjfi.hotspotar}
mkdir -p .cache
scratch=$(mktemp -d "$root/.cache/ipad-preflight.XXXXXX")
cleanup() {
  if [ "${work_created:-0}" = 1 ]; then
    git worktree remove --force "$work" 2>/dev/null || true
  fi
  rm -rf "$scratch"
  if [ "${lock_created:-0}" = 1 ]; then rmdir "$lock"; fi
}
trap cleanup EXIT
requested=${HOTSPOT_DEVICE:-}
reachable=0
# Each devicectl call has its own timeout. Never wait indefinitely for discovery or a tunnel.
for attempt in 1 2 3; do
  if xcrun devicectl --timeout 5 list devices --json-output "$scratch/devices.json" >/dev/null 2>&1 &&
    selection=$(python3 "$root/scripts/ipad_device.py" "$scratch/devices.json" "$requested" ${network_args[@]+"${network_args[@]}"} 2>"$scratch/selection-error"); then
    IFS=$'\t' read -r HOTSPOT_DEVICE transport <<< "$selection"
    if xcrun devicectl --timeout 8 device info details --device "$HOTSPOT_DEVICE" \
      --json-output "$scratch/details.json" >/dev/null 2>&1 &&
      transport=$(python3 "$root/scripts/ipad_device.py" "$scratch/details.json" --details \
        ${network_args[@]+"${network_args[@]}"} 2>"$scratch/selection-error"); then
      reachable=1
      break
    fi
    # Keep retries on the selected iPad, even if discovery order changes.
    requested=$HOTSPOT_DEVICE
  fi
  if [ "$attempt" != 3 ]; then sleep 1; fi
done
if [ "$reachable" != 1 ]; then
  echo "iPad is not reachable/paired. Public Wi-Fi (eduroam/guest) may block discovery; try a private hotspot." >&2
  if [ -s "$scratch/selection-error" ]; then cat "$scratch/selection-error" >&2; fi
  echo "Return to the Mac and plug in the cable; no build was started. Keep the iPad awake and unlocked." >&2
  exit 1
fi
echo "iPad reachable and paired via $transport"
if [ "$check_only" = 1 ]; then exit 0; fi
git fetch --quiet origin
commit=$(git rev-parse --short "$ref")
lock=.cache/ipad-install.lock
if ! mkdir "$lock" 2>/dev/null; then
  echo "Another iPad installation is active. No build was started." >&2
  exit 1
fi
lock_created=1
work=$scratch/source
git worktree add --quiet --detach "$work" "$ref"
work_created=1
echo "Building $ref ($commit) for $HOTSPOT_DEVICE"
xcodebuild -quiet -project "$work/app/HotspotAR/HotspotAR.xcodeproj" -scheme HotspotAR -configuration Debug \
  -destination "id=$HOTSPOT_DEVICE" -derivedDataPath .cache/ipad-derived \
  DEVELOPMENT_TEAM="$HOTSPOT_TEAM" PRODUCT_BUNDLE_IDENTIFIER="$bundle" -allowProvisioningUpdates build
xcrun devicectl --timeout 120 device install app --device "$HOTSPOT_DEVICE" .cache/ipad-derived/Build/Products/Debug-iphoneos/HotspotAR.app >/dev/null
stamp=$scratch/BUILD.txt
printf 'commit %s\nref %s\nbuilt %s\n' "$commit" "$ref" "$(date -u +%FT%TZ)" > "$stamp"
xcrun devicectl --timeout 60 device copy to --device "$HOTSPOT_DEVICE" --domain-type appDataContainer --domain-identifier "$bundle" \
  --source "$stamp" --destination Documents/BUILD.txt >/dev/null
rm -f "$stamp"
if [ "$with_results" = 1 ]; then
  xcrun devicectl --timeout 120 device copy to --device "$HOTSPOT_DEVICE" --domain-type appDataContainer --domain-identifier "$bundle" \
    --source "$work/results" --destination "Documents/results-$commit" >/dev/null
  echo "Copied results to Documents/results-$commit"
fi
xcrun devicectl --timeout 30 device process launch --terminate-existing --device "$HOTSPOT_DEVICE" "$bundle" >/dev/null
echo "Installed and launched HotspotAR $commit"
