#!/usr/bin/env bash
# The whole package: check and build the page from a clean folder, then one wheel in dist/.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf src/canopy/web dist
./scripts/check-web.sh
uv build --wheel
scripts=$(python3 -m zipfile -l dist/*.whl | grep -c 'canopy/web/assets/.*\.js ')
[ "$scripts" = 1 ] || { echo "The wheel should hold one page script, but it holds $scripts." >&2; exit 1; }
