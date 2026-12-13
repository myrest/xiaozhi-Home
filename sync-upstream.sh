#!/usr/bin/env bash
set -euo pipefail

ROOT="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
TARGET="${1:-main}"
if [[ -n "$(git -C "$ROOT" status --porcelain)" ]]; then
  printf '%s\n' 'Commit or stash all work before syncing upstream.' >&2
  exit 1
fi
if ! git -C "$ROOT" remote get-url upstream >/dev/null 2>&1; then
  printf '%s\n' 'Missing upstream remote; add the official xiaozhi-esp32-server repository.' >&2
  exit 1
fi

git -C "$ROOT" fetch upstream "$TARGET"
upstream_commit="$(git -C "$ROOT" rev-parse FETCH_HEAD^{commit})"
cache_upstream="refs/xiaozhi/sync/upstream"
cache_split="refs/xiaozhi/sync/server"
previous_upstream="$(git -C "$ROOT" rev-parse -q --verify "$cache_upstream" || true)"
previous_split="$(git -C "$ROOT" rev-parse -q --verify "$cache_split" || true)"
if [[ -z "$previous_upstream" || -z "$previous_split" ]]; then
  previous_upstream="f7374a34765c994c5532e5b4141bb34117f19967"
  previous_split="5b19d7094ea664ef92f3658dcddbc5ccafbfb88b"
fi
if git -C "$ROOT" merge-base --is-ancestor "$previous_split" HEAD \
  && [[ "$(git -C "$ROOT" rev-parse "$upstream_commit:main/xiaozhi-server")" == \
        "$(git -C "$ROOT" rev-parse "$previous_upstream:main/xiaozhi-server")" ]]; then
  printf '%s\n' 'Upstream server tree unchanged; already integrated.'
  exit 0
fi
temp_dir="$(mktemp -d)"
cleanup() {
  git -C "$ROOT" worktree remove --force "$temp_dir" >/dev/null 2>&1 || true
  rmdir "$temp_dir" 2>/dev/null || true
}
trap cleanup EXIT

git -C "$ROOT" worktree add --detach --no-checkout "$temp_dir" "$upstream_commit"
mkdir -p "$temp_dir/main/xiaozhi-server"
split_commit="$(git -C "$temp_dir" subtree split --prefix=main/xiaozhi-server "$upstream_commit")"
printf 'Merging upstream %s (server history %s) into services/server.\n' "$upstream_commit" "$split_commit"
if ! git -C "$ROOT" subtree merge --prefix=services/server "$split_commit"; then
  printf '%s\n' 'Upstream merge failed or has conflicts. Inspect git status; resolve or run git merge --abort.' >&2
  exit 1
fi
git -C "$ROOT" update-ref "$cache_split" "$split_commit"
git -C "$ROOT" update-ref "$cache_upstream" "$upstream_commit"
printf '%s\n' 'Upstream merge complete. Review and test before deploying.'
