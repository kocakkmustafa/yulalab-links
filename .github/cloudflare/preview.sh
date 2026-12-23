#!/bin/sh
# YL-034: the deploy command of the Workers preview (Workers Builds: root directory /, no build command).
#   sh .github/cloudflare/preview.sh [--dry-run]
# It can only reach the preview Worker; see deploy.sh.
exec sh "$(dirname "$0")/deploy.sh" preview "$@"
