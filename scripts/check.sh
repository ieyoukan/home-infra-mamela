#!/usr/bin/env bash
# Check all production declarations offline. No API, approval or apply.
set -euo pipefail
cd "$(dirname "$0")/.."
export EMELA_POMEPROXY=off
for dir in prod/nginx prod/k3s prod/guests; do
  test -s "$dir/mamela.require.toml" || { echo "Missing $dir/mamela.require.toml" >&2; exit 1; }
  mamela pin --check "$dir"
  mamela caps --check "$dir"
done
# An older evaluator might silently ignore the file. Exercise the actual gate.
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R prod/common "$tmp/common"
cp -R prod/k3s "$tmp/negative"
printf '\nfields = ["intentionallyOmitted"]\n' >> "$tmp/negative/mamela.require.toml"
if mamela eval --json "$tmp/negative" >/dev/null 2>"$tmp/reason" || ! grep -q MAM-EVAL-0701 "$tmp/reason"; then
  echo "The evaluator did not reject duplicate fields. Upgrade Mamela before deployment." >&2
  exit 1
fi
echo "Declaration requirements enforced."
