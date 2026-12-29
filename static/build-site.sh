#!/usr/bin/env bash
# Joins the interface, the planetary calculator and the exported data into one folder of plain files.
# usage: static/build-site.sh <exported data folder> <site folder>
set -euo pipefail
cd "$(dirname "$0")/.."; DATA=$(realpath "$1"); SITE=$(realpath -m "$2")
(cd web && NEXT_PUBLIC_STATIC=1 npx next build)
rm -rf "$SITE"; mkdir -p "$SITE"; cp -r web/.next-static/. "$SITE/"
# the pages share one address and use #module links, so only index.html is kept
find "$SITE" -maxdepth 1 -mindepth 1 ! -name index.html ! -name 404.html ! -name _next ! -name img ! -name icon.png ! -name calc-worker.js -exec rm -rf {} +
mkdir -p "$SITE/swe"; cp -r web/node_modules/swisseph-wasm/{src,wasm,LICENSE} "$SITE/swe/"
cp -r "$DATA" "$SITE/data"; touch "$SITE/.nojekyll"
echo "site ready: $(find "$SITE" -type f | wc -l) files, $(du -sh "$SITE" | cut -f1)"
