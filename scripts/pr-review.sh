#!/usr/bin/env bash
# Markdown for a PR: how its capabilities (mamela.caps) and graphs differ from the merge base.
# Fails when a mamela.caps of the PR is not exactly what its declaration can do.
set -euo pipefail
base="$(git merge-base "$1" HEAD)"
tmp="$(mktemp -d)"
git worktree add -q --detach "$tmp/base" "$base"
trap 'git worktree remove --force "$tmp/base"; rm -rf "$tmp"' EXIT

graph() { # the declaration in $1, or nothing when that side does not have it
  [[ -f "$1/Pome.toml" ]] || return 0
  (cd "$1" && "$MAMELA_TOOLCHAIN_DIR/emela" pome install >&2 && git diff --exit-code -- Pome.lock >&2)
  mamela eval --json "$1" | jq -S .
}
show() { # a diff ($2) under a title ($1)
  printf '### %s\n\n' "$1"
  if [[ -s "$2" ]]; then printf '~~~~diff\n%s\n~~~~\n\n' "$(<"$2")"; else printf 'No change.\n\n'; fi
}

echo '実環境は見ていない（plan ではない）。実際の操作は Control Plane の plan で確かめる。'
echo
git diff "$base" HEAD -- 'prod/*/mamela.caps' > "$tmp/caps.diff"
show 'mamela.caps' "$tmp/caps.diff"
failed=0
for dir in $( (ls -d prod/*/ && cd "$tmp/base" && ls -d prod/*/) | sort -u); do
  dir="${dir%/}"
  [[ "$dir" != prod/common ]] || continue # values only: its changes show in the stacks
  graph "$tmp/base/$dir" > "$tmp/a"
  graph "$dir" > "$tmp/b"
  diff -u --label base --label head "$tmp/a" "$tmp/b" > "$tmp/graph.diff" || [[ $? == 1 ]]
  show "$dir (graph)" "$tmp/graph.diff"
  if [[ -f "$dir/Pome.toml" ]] && ! mamela caps --check "$dir" >&2; then
    printf '**`%s/mamela.caps` is not what the declaration can do:** run `mamela caps --write %s`.\n\n' "$dir" "$dir"
    failed=1
  fi
done
exit "$failed"
