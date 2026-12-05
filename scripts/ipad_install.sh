#!/usr/bin/env bash
# Build Nuclei GO from a git ref (default origin/main) in a clean worktree and install it on a connected iPad.
# Usage: scripts/ipad_install.sh [git-ref] [--with-results]
# Needs Xcode, a paired iPad and HOTSPOT_TEAM (Apple development team ID), e.g. in the ignored file .ipad-install.env:
#   HOTSPOT_TEAM=ABCDE12345
#   HOTSPOT_DEVICE=<device UDID, optional; the first connected iPad is used otherwise>
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
[ -f .ipad-install.env ] && . ./.ipad-install.env
ref=origin/main
with_results=0
for arg in "$@"; do
  case "$arg" in
    --with-results) with_results=1 ;;
    *) ref=$arg ;;
  esac
done
: "${HOTSPOT_TEAM:?Set HOTSPOT_TEAM (Apple development team ID) in .ipad-install.env or the environment}"
bundle=cz.hackfjfi.hotspotar
git fetch --quiet origin
commit=$(git rev-parse --short "$ref")
if [ -z "${HOTSPOT_DEVICE:-}" ]; then
  list=$(mktemp)
  xcrun devicectl list devices --json-output "$list" >/dev/null
  HOTSPOT_DEVICE=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["result"]["devices"]; print(next(x["hardwareProperties"]["udid"] for x in d if x["hardwareProperties"].get("deviceType")=="iPad"))' "$list")
  rm -f "$list"
fi
work=.cache/ipad-build
git worktree remove --force "$work" 2>/dev/null || rm -rf "$work"
git worktree add --quiet --detach "$work" "$ref"
trap 'git worktree remove --force "$work" 2>/dev/null || true' EXIT
echo "Building $ref ($commit) for $HOTSPOT_DEVICE"
xcodebuild -quiet -project "$work/app/HotspotAR/HotspotAR.xcodeproj" -scheme HotspotAR -configuration Debug \
  -destination "id=$HOTSPOT_DEVICE" -derivedDataPath .cache/ipad-derived \
  DEVELOPMENT_TEAM="$HOTSPOT_TEAM" -allowProvisioningUpdates build
xcrun devicectl device install app --device "$HOTSPOT_DEVICE" .cache/ipad-derived/Build/Products/Debug-iphoneos/HotspotAR.app >/dev/null
stamp=$(mktemp)
printf 'commit %s\nref %s\nbuilt %s\n' "$commit" "$ref" "$(date -u +%FT%TZ)" > "$stamp"
xcrun devicectl device copy to --device "$HOTSPOT_DEVICE" --domain-type appDataContainer --domain-identifier "$bundle" \
  --source "$stamp" --destination Documents/BUILD.txt >/dev/null
rm -f "$stamp"
if [ "$with_results" = 1 ]; then
  xcrun devicectl device copy to --device "$HOTSPOT_DEVICE" --domain-type appDataContainer --domain-identifier "$bundle" \
    --source "$work/results" --destination "Documents/results-$commit" >/dev/null
  echo "Copied results to Documents/results-$commit"
fi
xcrun devicectl device process launch --terminate-existing --device "$HOTSPOT_DEVICE" "$bundle" >/dev/null
echo "Installed and launched Nuclei GO $commit"
