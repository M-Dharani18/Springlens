#!/usr/bin/env bash
# Fetch the two evaluation codebases at the exact commits used in the SpringLens paper.
# Safe to re-run. Usage: bash fetch_corpora.sh [target_dir]   (default: ./corpora)
set -euo pipefail

DEST="${1:-corpora}"

PETCLINIC_URL="https://github.com/spring-projects/spring-petclinic"          # paper ref [13]
PETCLINIC_SHA="b3ee2c53e76e9267f03551a7cd36b0983c859c56"
REALWORLD_URL="https://github.com/gothinkster/spring-boot-realworld-example-app"  # paper ref [14]
REALWORLD_SHA="ee17e31aafe733d98c4853c8b9a74d7f2f6c924a"

fetch_pinned() {
  local name="$1" url="$2" sha="$3" dir="$DEST/$1"
  mkdir -p "$dir"
  if [ ! -d "$dir/.git" ]; then
    git -C "$dir" init -q
    git -C "$dir" remote add origin "$url"
  fi
  if [ "$(git -C "$dir" rev-parse -q --verify HEAD 2>/dev/null || true)" = "$sha" ]; then
    echo "$name: already at $sha"
    return
  fi
  # Fetch only the pinned commit; fall back to a full fetch if the server refuses by-SHA fetches.
  git -C "$dir" fetch -q --depth 1 origin "$sha" 2>/dev/null || git -C "$dir" fetch -q origin
  git -C "$dir" checkout -q --detach "$sha"
  echo "$name: checked out $(git -C "$dir" rev-parse HEAD)"
}

fetch_pinned spring-petclinic "$PETCLINIC_URL" "$PETCLINIC_SHA"
fetch_pinned spring-boot-realworld-example-app "$REALWORLD_URL" "$REALWORLD_SHA"
