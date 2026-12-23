#!/bin/bash
B=https://noaa-cdr-precip-cmorph-pds.s3.amazonaws.com/data/30min/8km/2024/07
D=/tmp/kaemi/rain/raw/cmorph_8km30
for day in 21 22 23 24 25 26 27; do for h in $(seq -w 0 23); do
 f=CMORPH_V1.0_ADJ_8km-30min_202407${day}${h}.nc
 [ -s $D/$f ] || curl -s -f -m 120 --retry 3 -o $D/$f "$B/$day/$f" || echo "FAIL $f"
done; done; echo DONE
