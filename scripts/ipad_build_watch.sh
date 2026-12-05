#!/usr/bin/env bash
# Install queued iPad builds. GitHub Actions opens an issue labelled "ipad-build" for every
# main commit with app changes that passed CI (.github/workflows/ipad-build-queue.yml).
# This script installs the newest such commit with scripts/ipad_install.sh, reports the
# result on the issue and closes it. Logs stay local in .cache/ipad-build-logs/.
# Usage: scripts/ipad_build_watch.sh [--once] [--interval SECONDS]
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
once=0
interval=120
while [ $# -gt 0 ]; do
  case "$1" in
    --once) once=1 ;;
    --interval) interval=$2; shift ;;
    *) echo "Usage: $0 [--once] [--interval SECONDS]" >&2; exit 2 ;;
  esac
  shift
done

logs=.cache/ipad-build-logs
lock=.cache/ipad-build-watch.lock
mkdir -p "$logs"
if ! mkdir "$lock" 2>/dev/null; then
  echo "Another ipad_build_watch.sh is running (remove $lock if it is stale)" >&2
  exit 1
fi
trap 'rmdir "$lock"' EXIT

# Prints "<issue number> <commit sha>" of the newest open request that has not failed.
next_request() {
  gh issue list --label ipad-build --state open --limit 50 --json number,body,labels --jq '
    [.[] | select(all(.labels[]; .name != "ipad-build-failed"))
         | {n: .number, s: (.body | capture("ipad-build sha=(?<s>[0-9a-f]{40})").s // "")}
         | select(.s != "")]
    | sort_by(.n) | last // empty | "\(.n) \(.s)"'
}

process() {
  local request issue sha short log status
  request=$(next_request) || { echo "Could not read build requests from GitHub" >&2; return 0; }
  if [ -z "$request" ]; then
    return 0
  fi
  read -r issue sha <<<"$request"
  short=${sha:0:7}
  log="$logs/issue-$issue.log"
  echo "$(date '+%H:%M:%S') Installing $short from issue #$issue"
  git fetch --quiet origin
  status=0
  scripts/ipad_install.sh "$sha" >"$log" 2>&1 || status=$?
  if [ "$status" = 0 ]; then
    gh issue close "$issue" --reason completed \
      --comment "Nainstalováno do iPadu: \`$short\` ($(date -u '+%Y-%m-%d %H:%M UTC'))." >/dev/null
    echo "$(date '+%H:%M:%S') Installed $short"
  else
    # Only the exit code goes to GitHub; the log can contain local paths and device names.
    gh issue edit "$issue" --add-label ipad-build-failed >/dev/null
    gh issue comment "$issue" --body "Instalace \`$short\` selhala (kód $status). Log je jen na Macu v \`$log\`. Po opravě odeberte štítek \`ipad-build-failed\` a build se zopakuje." >/dev/null
    echo "$(date '+%H:%M:%S') Failed $short (exit $status), see $log" >&2
  fi
}

while :; do
  process || echo "$(date '+%H:%M:%S') Build check failed; retrying later" >&2
  [ "$once" = 1 ] && break
  sleep "$interval"
done
