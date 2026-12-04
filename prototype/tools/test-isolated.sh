#!/usr/bin/env bash
set -euo pipefail
prototype_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges \
  --mount "type=bind,source=$prototype_root,target=/source,readonly" \
  --tmpfs /work:exec,size=1g --tmpfs /tmp:exec,size=512m --tmpfs /root:size=128m \
  --workdir /work swift:6.0.3-bookworm \
  bash -c 'cp -R /source/Sources /source/Tests /source/Package.swift /work/
swift test --scratch-path /work/.build'
