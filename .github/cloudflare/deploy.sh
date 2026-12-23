#!/bin/sh
# YL-034, YL-110: the one deploy path of both Workers of the links site.
#   sh .github/cloudflare/deploy.sh <preview|production>             # needs the account
#   sh .github/cloudflare/deploy.sh <preview|production> --dry-run   # packs, uploads nothing, needs no account
# Stages the package outside the checkout, then runs the locked wrangler on the config of that Worker.
set -eu
usage() { echo "usage: deploy.sh <preview|production> [--dry-run]" >&2; exit 2; }
case "${1:-}" in
  preview) name=yulalab-links-preview config=wrangler.jsonc ;;
  production) name=yulalab-links config=wrangler.production.jsonc ;;
  *) usage ;;
esac
shift
[ "$#" -eq 0 ] || { [ "$#" -eq 1 ] && [ "$1" = "--dry-run" ]; } || usage
# wrangler prefers this variable over the name in the config: never deploy onto another Worker.
[ "${WRANGLER_CI_OVERRIDE_NAME:-$name}" = "$name" ] || {
  echo "refused: this command deploys only to the Worker $name" >&2; exit 2; }
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 .github/ci/workers_stage.py "$tmp/stage"
(cd .github/cloudflare && npm ci --ignore-scripts --no-audit --no-fund)
.github/cloudflare/node_modules/.bin/wrangler deploy --config ".github/cloudflare/$config" --assets "$tmp/stage" "$@"
