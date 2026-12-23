# Typhoon Gaemi (2024-07-23 to 07-26): input and validation data

Study box: TWD97 TM2 (EPSG:3826) x 176000-180980, y 2502000-2506980.
In WGS84 this is about lon 120.280-120.3285, lat 22.6165-22.6615.
All times in the CSV files are UTC. Local time is UTC+8.

Collected: 2026-12-23. No TLS check was bypassed.
history.colife.org.tw was not used (expired certificate; Archi decided not to use it).

## Summary

| Need | Status | File |
|---|---|---|
| Hourly rain gauges | Found (third-party archive of CWA CODIS data) | `cwa_codis_hourly_github_raingel.csv` |
| Flood sensor depth | Found (third-party snapshots of Civil IoT STA) | `flood_depth_kiang_box.csv` |
| Gridded rain | Substitutes: CMORPH CDR, ERA5 | `cmorph_cdr_8km30min_box.csv`, `era5_hourly_tp_box.csv` |
| Tide, Kaohsiung Harbour | Not found. Only one check value (peak 136 cm, NCDR) | - |
| Love River water level | Not found. Station names only (NCDR) | `station_metadata_sta.csv` (sensors in box, no river stage) |

## 1. Hourly rain gauges

- Source: https://github.com/Raingel/historical_weather, commit e3eb84abebd519e3bed9bcb66f6a730d4749cb44,
  files `data/<ID>/<ID>_2024.csv`. The README says the data comes from CWA CODIS
  (https://codis.cwa.gov.tw/StationData).
- License: the repository has no license file. The CWA data is under the
  Open Government Data License, version 1.0. Treat the archive as third-party.
- Range: hourly, local 2024-07-22 01:00 to 2024-07-28 00:00 (144 rows for each station).
- Stations: C0V700 Sanmin and C0V490 Xinxing are inside the box. C0V690 Gushan is about 0.4 km west
  of the box. 11 more stations are within about 15 km (467441 Kaohsiung and others).
- Assumptions (not verified): the time stamp is local time; the value is the rain in the hour that
  ends at the time stamp; -9.8 means trace (set to 0); -999.6 means missing (left blank, `flag` column).
  The official CODIS download would confirm these.
- Totals, local 07-23 to 07-26 (printed by the extraction code):

| Station | Total (mm) | Max 1 h (mm) | Time of max (local) |
|---|---|---|---|
| C0V700 Sanmin | 625.0 | 72.5 | 07-25 10:00 |
| C0V490 Xinxing | 620.0 | 75.5 | 07-25 10:00 |
| C0V690 Gushan | 439.0 | 51.5 | 07-25 10:00 |
| 467441 Kaohsiung | 789.5 | 96.5 | 07-25 12:00 |

- Check: the NCDR report gives Sanmin max 1 h = 72.5 mm and Gushan 51.5 mm. These agree.

## 2. Flood sensor depth

- Source: https://github.com/kiang/cit_water. It stores a 10-minute git snapshot of the latest
  observation of each flood-depth datastream of `sta.colife.org.tw/STA_WaterResource_v2`.
  865 commits, c713a18b (2024-07-22 00:01 +08) to e2fbc7d2 (2024-07-28 00:01 +08).
- License: repository MIT. Civil IoT data: Open Government Data License, version 1.0.
- Range: 2024-07-21T15Z to 2024-07-27T15Z. Spacing is about 10 min when wet and about 1 h when dry.
  A snapshot gives only the latest value, so short peaks between snapshots can be missing.
- 16 sensors are inside the box (`in_box = 1`). 5 more are within 500 m of the box (`in_box = 0`).
- Largest peaks inside the box: FL0002 144 cm, FL0003 136 cm, RV1056 84.5 cm, RV1050 70.6 cm,
  RV1053 70.2 cm, RV1058 69.6 cm. Most peaks are at 02-04 UTC on 07-25 (10-12 local).
- Check: NCDR reports about 70 cm at Sanmin St / Hebei 2nd Rd Lane 150 (RV1050) and more than 80 cm
  at Makadao Rd (RV1056). These agree.
- Open question: 144 cm and 136 cm are very deep for street sensors. They can be real or sensor
  saturation. Not checked.

## 3. Gridded rain (substitutes)

- NOAA CMORPH CDR v1.0, 8 km, 30 min.
  https://noaa-cdr-precip-cmorph-pds.s3.amazonaws.com/data/30min/8km/2024/07/ . Public domain.
  The cell at lon 120.3032, lat 22.6319 covers almost all of the box.
  Local 07-23 to 07-26: 317.5 mm, max 7.1 mm per 30 min. This is about half of the gauge total.
- ECMWF ERA5 hourly total precipitation, 0.25 deg. gs://gcp-public-data-arco-era5 (ARCO zarr v3).
  Copernicus licence (attribution required). Nearest cell lat 22.75, lon 120.25:
  474.8 mm, max 22.2 mm/h.
- Use: only as a check or a fallback. Both smooth the peaks strongly. The model input must be the gauges.
- Note: the `box_overlap_weighted_mean` row in the CMORPH file used a wrong box (shifted about
  1.5 km west). The value differs from the single-cell value by less than 1 mm. Use the cell rows.

## 4. Tide and Love River water level: missing

- NCDR (113年凱米颱風災情彙整報告): Kaohsiung tide station peak 136 cm on 07-25, at the same time
  as the peak rain. Datum not stated in the text. The Love River stations are Zhongdu Bridge,
  Xingfu River and Zhongzheng Bridge. Their stage is only in figure 3.1.6.7.
- No public time series was reachable from the cloud. The Civil IoT STA has no river stage
  datastream inside the box.
- To get them (needs Archi):
  1. CWA tide gauge Kaohsiung, 2024-07: https://codis.cwa.gov.tw or https://opendata.cwa.gov.tw
     (allowlist the host, or download on your own PC).
  2. Love River stage (10 min, TWVD2001) at Zhongdu Bridge, Xingfu River, Zhongzheng Bridge:
     ask the Kaohsiung City Water Resources Bureau (https://wrb.kcg.gov.tw).
  3. WRA station lists: https://opendata.wra.gov.tw (allowlist), https://fhy.wra.gov.tw.

## Scripts

`scripts/` holds the extraction scripts as they ran. They use absolute paths under `/tmp/kaemi/`.
They are a record, not a pipeline. `extract_citwater_wide.py` uses a coarse lon/lat filter; the
exact TM2 box filter was applied after it.
