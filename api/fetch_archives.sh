#!/usr/bin/env bash
# Downloads every historical archive used by the platform into data/raw. Safe to re-run.
set -uo pipefail
cd "${1:-data/raw}"
g(){ [ -s "$2" ] && [ -z "${REFRESH:-}" ] && return; for i in 1 2 3 4; do curl -fsSL -m 300 "$1" -o "$2.tmp" && mv "$2.tmp" "$2" && return; sleep 2; done; echo "FAILED $1"; rm -f "$2.tmp"; }
export -f g
g https://www.sidc.be/SILSO/INFO/sndtotcsv.php silso_daily.csv
g https://www.sidc.be/SILSO/INFO/snmtotcsv.php silso_monthly.csv
g https://www.sidc.be/SILSO/INFO/snmstotcsv.php silso_smoothed.csv
g https://www.sidc.be/SILSO/INFO/snytotcsv.php silso_yearly.csv
g https://kp.gfz.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt gfz_kp.txt
g https://cdaw.gsfc.nasa.gov/CME_list/UNIVERSAL_ver2/text_ver/univ_all.txt cdaw_cme.txt
Y=$(date -u +%Y)
N=https://www.ngdc.noaa.gov/stp/space-weather/solar-data/solar-features/solar-flares/x-rays/goes/xrs
{ for y in $(seq 1975 2016); do s=$y; [ $y = 2015 ] && s=2015_modifiedreplacedmissingrows; echo "$N/goes-xrs-report_$s.txt flare_$y.txt"; done
  echo "$N/goes-xrs-report_2017-ytd.txt flare_2017.txt"
  for y in $(seq 1963 $Y); do echo "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2_$y.dat omni2_$y.dat"; done
} | xargs -P 6 -L 1 bash -c 'g "$0" "$1"'
