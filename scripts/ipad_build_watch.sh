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
    --interval)
      if [ $# -lt 2 ] || ! [[ "$2" =~ ^[1-9][0-9]*$ ]]; then
        echo "The interval must be a positive number of seconds" >&2
        exit 2
      fi
      interval=$2; shift ;;
    *) echo "Usage: $0 [--once] [--interval SECONDS]" >&2; exit 2 ;;
  esac
  shift
done

logs=.cache/ipad-build-logs
lock=.cache/ipad-build-watch.lock
mkdir -p "$logs"
# Keep an OS lock across exec. It is released after a crash, without deleting a
# lock file that another process might already have opened. Python is also needed
# by ipad_install.sh and fcntl.flock is available on macOS.
if [ "${IPAD_BUILD_WATCH_LOCKED:-}" != 1 ]; then
  # Reconstruct validated arguments without empty arrays under Bash 3.2 nounset.
  if [ "$once" = 1 ]; then set -- --once; fi
  exec python3 - "$lock" "$0" --interval "$interval" "$@" <<'PYLOCK'
import fcntl
import os
import sys

lock = open(sys.argv[1], "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit("Another ipad_build_watch.sh is running")
os.set_inheritable(lock.fileno(), True)
os.environ["IPAD_BUILD_WATCH_LOCKED"] = "1"
os.execvp("bash", ["bash", sys.argv[2], *sys.argv[3:]])
PYLOCK
fi

# Prints "<issue number> <commit sha>" of the newest open request that has not failed.
next_request() {
  gh issue list --label ipad-build --state open --limit 50 --json number,body,labels --jq '
    [.[] | select(all(.labels[]; .name != "ipad-build-failed"))
         | {n: .number, s: (.body | capture("^<!-- ipad-build sha=(?<s>[0-9a-f]{40}) -->").s // "")}
         | select(.s != "")]
    | sort_by(.n) | last // empty | "\(.n) \(.s)"'
}

process() {
  local request issue sha short log status result
  request=$(next_request) || { echo "Could not read build requests from GitHub" >&2; return 1; }
  if [ -z "$request" ]; then
    return 0
  fi
  read -r issue sha <<<"$request"
  short=${sha:0:7}
  log="$logs/issue-$issue.log"
  echo "$(date '+%H:%M:%S') Installing $short from issue #$issue"
  result="$logs/issue-$issue.status"
  if [ -f "$result" ]; then
    # Retry reporting without installing a second time after a GitHub outage.
    status=$(cat "$result") || return 1
  else
    git fetch --quiet origin >"$log" 2>&1 || return 1
    status=0
    if git merge-base --is-ancestor "$sha" origin/main >>"$log" 2>&1; then
      scripts/ipad_install.sh "$sha" >>"$log" 2>&1 || status=$?
    else
      # Issue bodies are editable. Never build a commit outside the main history.
      status=125
    fi
    printf '%s\n' "$status" >"$result" || return 1
  fi
  if [ "$status" = 0 ]; then
    gh issue close "$issue" --reason completed \
      --comment "Installed on the iPad: \`$short\` ($(date -u '+%Y-%m-%d %H:%M UTC'))." >/dev/null || return 1
    echo "$(date '+%H:%M:%S') Installed $short"
  else
    # Only the exit code goes to GitHub; no paths, device names or log contents.
    gh issue comment "$issue" --body "Installation of \`$short\` failed (exit $status). The log remains local on the Mac. Remove \`ipad-build-failed\` after fixing the problem to retry." >/dev/null || return 1
    gh issue edit "$issue" --add-label ipad-build-failed >/dev/null || return 1
    rm -f "$result"
    echo "$(date '+%H:%M:%S') Failed $short (exit $status), see $log" >&2
  fi
}

while :; do
  if ! process; then
    echo "$(date '+%H:%M:%S') Build check failed; retrying later" >&2
    [ "$once" = 1 ] && exit 1
  fi
  [ "$once" = 1 ] && break
  sleep "$interval"
done
