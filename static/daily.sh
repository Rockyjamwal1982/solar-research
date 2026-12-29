#!/usr/bin/env bash
# The daily update: download, import, test, check, build. Leaves the finished site in $OUT/site and stops with an error if anything looks wrong.
# Needs: PostgreSQL (VSO_DATABASE_URL, an empty or existing database), Python packages from api/requirements.txt, Node.
set -euo pipefail
cd "$(dirname "$0")/.."; ROOT=$PWD; OUT=${OUT:-$ROOT/out}; export VSO_DATA_DIR=${VSO_DATA_DIR:-$ROOT/data} PYTHONUNBUFFERED=1; RAW=$VSO_DATA_DIR/raw; mkdir -p "$RAW" "$OUT"
say(){ echo; echo "== $* =="; }
if [ -z "${SKIP_DOWNLOAD:-}" ]; then
  say "1. Download"; Y=$(date -u +%Y)
  # files that change are fetched again; a source that does not answer keeps its last good file
  for f in silso_daily.csv silso_monthly.csv silso_smoothed.csv silso_yearly.csv gfz_kp.txt cdaw_cme.txt "omni2_$Y.dat" "omni2_$((Y-1)).dat"; do [ ! -s "$RAW/$f" ] || mv "$RAW/$f" "$RAW/$f.prev"; done
  bash api/fetch_archives.sh "$RAW" 2>&1 | tee "$OUT/download.log"
  for p in "$RAW"/*.prev; do [ -e "$p" ] || continue; t=${p%.prev}; if [ -s "$t" ]; then rm "$p"; else mv "$p" "$t"; echo "KEPT the last good copy of $(basename "$t")" | tee -a "$OUT/download.log"; fi; done
  REFRESH=1 python3 api/fetch_hek_donki.py "$RAW" || echo "KEPT the last good flare or CME file" | tee -a "$OUT/download.log"
fi
python3 static/check.py raw "$RAW"
say "2. Import"; cd api; python3 -m alembic upgrade head; python3 -m app.cli import; python3 -m app.cli seed; python3 -m app.cli live || true
say "3. Tests and export"; python3 -m app.export "$OUT/data"; cd ..
say "4. Safety checks"; python3 static/check.py data "$OUT/data" ${LIVE_URL:+--previous "$LIVE_URL"}
say "5. Build the pages"; bash static/build-site.sh "$OUT/data" "$OUT/site"
say "6. Compare with the server's answers"; (cd api && python3 -m tools.parity_cases "$OUT/cases.json"); (cd web && VSO_SITE="$OUT/site" VSO_CASES="$OUT/cases.json" npx vitest run)
