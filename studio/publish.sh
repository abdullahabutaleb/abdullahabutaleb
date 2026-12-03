#!/usr/bin/env bash
set -euo pipefail

asset="${1:?Pass the generated room.svg}"
test -s "$asset"
ref=refs/heads/studio-assets
temp_dir=$(mktemp -d)
stage="$temp_dir/worktree"

cleanup() {
  if [[ -d "$stage" ]]; then
    git worktree remove --force "$stage"
  fi
  rmdir "$temp_dir"
}
trap cleanup EXIT

if git ls-remote --exit-code --heads origin "$ref" >/dev/null; then
  git fetch --no-tags --depth=1 origin "$ref"
  git worktree add --detach "$stage" FETCH_HEAD
else
  status=$?
  if [[ "$status" -ne 2 ]]; then
    exit "$status"
  fi
  git worktree add --detach "$stage" HEAD
  git -C "$stage" switch --orphan studio-assets-init
fi

cp "$asset" "$stage/room.svg"
git -C "$stage" add -- room.svg
if git -C "$stage" diff --cached --quiet; then
  exit 0
fi
git -C "$stage" -c user.name='github-actions[bot]' \
  -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
  commit -m 'Refresh Amber Lamplight'
git -C "$stage" push origin "HEAD:$ref"
