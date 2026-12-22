#!/bin/sh
# YL-034: the one deploy command of the Workers preview (Workers Builds: root directory /, no build command).
#   sh .github/cloudflare/preview.sh             # in Workers Builds, which supplies the account
#   sh .github/cloudflare/preview.sh --dry-run   # anywhere: packs the preview, uploads nothing, needs no account
# Stages the package outside the checkout, then runs the locked wrangler on the preview config.
set -eu
[ "$#" -eq 0 ] || { [ "$#" -eq 1 ] && [ "$1" = "--dry-run" ]; } || { echo "usage: preview.sh [--dry-run]" >&2; exit 2; }
# wrangler prefers this variable over the name in the config: never deploy onto another Worker.
[ "${WRANGLER_CI_OVERRIDE_NAME:-yulalab-links-preview}" = "yulalab-links-preview" ] || {
  echo "refused: this command deploys only to the Worker yulalab-links-preview" >&2; exit 2; }
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 .github/ci/workers_stage.py "$tmp/stage"
(cd .github/cloudflare && npm ci --ignore-scripts --no-audit --no-fund)
.github/cloudflare/node_modules/.bin/wrangler deploy --config .github/cloudflare/wrangler.jsonc --assets "$tmp/stage" "$@"
