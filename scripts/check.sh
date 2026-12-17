#!/usr/bin/env bash
# Check all production declarations offline. No API, approval or apply.
set -euo pipefail
cd "$(dirname "$0")/.."
export EMELA_POMEPROXY=off
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [[ $# == 2 && $1 == --same-as ]]; then
  base=$(git rev-parse --verify --end-of-options "$2^{commit}")
  mkdir "$tmp/base"
  git archive "$base" prod | tar -xf - -C "$tmp/base"
elif [[ $# != 0 ]]; then
  echo "Usage: scripts/check.sh [--same-as <base-commit>]" >&2
  exit 2
fi
# Use the same stack list for evaluation and cluster-wide validation.
names=$(scripts/review.sh stacks)
read -r -a stacks <<< "$names"
for stack in "${stacks[@]}"; do
  dir="prod/$stack"
  test -s "$dir/mamela.require.toml" || { echo "Missing $dir/mamela.require.toml" >&2; exit 1; }
  mamela pin --check "$dir"
  mamela caps --check "$dir"
  mamela eval --json --twice "$dir" > "$tmp/$stack.json"
  if [[ -d "$tmp/base" ]]; then
    mamela eval --json "$tmp/base/$dir" > "$tmp/$stack.base.json"
    mamela check --diff "$tmp/base/$dir" "$dir"
  fi
done
scripts/review.sh graphs "$tmp"
# An older evaluator might silently ignore the file. Exercise the actual gate.
cp -R prod/common "$tmp/common"
cp -R prod/k3s "$tmp/negative"
printf '\nfields = ["intentionallyOmitted"]\n' >> "$tmp/negative/mamela.require.toml"
if mamela eval --json "$tmp/negative" >/dev/null 2>"$tmp/reason" || ! grep -q MAM-EVAL-0701 "$tmp/reason"; then
  echo "The evaluator did not reject duplicate fields. Upgrade Mamela before deployment." >&2
  exit 1
fi
echo "Declaration requirements enforced."
