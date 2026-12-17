#!/usr/bin/env bash
# Run at the repository root. A prebuilt home-review needs no Go installation.
set -euo pipefail
export EMELA_POMEPROXY=off
if [[ -n "${HOME_REVIEW_BIN:-}" ]]; then
  exec "$HOME_REVIEW_BIN" "$@"
fi
export GOPROXY=off GOTOOLCHAIN=local GOWORK=off
exec go run -mod=readonly ./cmd/home-review "$@"
