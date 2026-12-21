#!/usr/bin/env bash
# Install, generate, check, test and build the page. The result lands in src/canopy/web.
set -euo pipefail
cd "$(dirname "$0")/../web"
export CI=1
if command -v pnpm >/dev/null; then run=(pnpm); else run=(npx -y pnpm@12.15.0); fi
frozen=--frozen-lockfile
[ -f pnpm-lock.yaml ] || frozen=--no-frozen-lockfile
"${run[@]}" install "$frozen"
"${run[@]}" run api:types
"${run[@]}" run build
"${run[@]}" run "${1:-format:check}"
"${run[@]}" run lint
"${run[@]}" run test
