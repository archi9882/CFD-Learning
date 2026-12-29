# Typhoon Gaemi (2024-07-23 to 07-26): input and validation data

Study box: TWD97 TM2 (EPSG:3826) x 176000-180980, y 2502000-2506980.
In WGS84 this is about lon 120.280-120.3285, lat 22.6165-22.6615.
All times in the CSV files are UTC. Local time is UTC+8.

Collected: 2026-12-23. Official files added: 2026-12-28.

On 2026-12-28 Archi decided to get the official files from history.colife.org.tw.
Its TLS certificate expired on 2026-11-21. The download used `scripts/colife_history.py
--pin-expired-cert`. It accepts only the one known Sectigo certificate
(SHA-256 A024490C...6DD6) and refuses every other certificate. No other TLS check was bypassed.

## Summary

| Need | Status | File |
|---|---|---|
| Rain gauges, 10 min (primary) | Found, official (CWA via Civil IoT history) | `cwa_rain10min_colife_official.csv` |
| Flood sensor depth (primary) | Found, official (Civil IoT history) | `flood_depth_colife_official_box.csv` |
| Hourly rain gauges (cross-check) | Third-party archive of CWA CODIS data; approved by Archi 2026-12-28 | `cwa_codis_hourly_github_raingel.csv` |
| Flood sensor depth (cross-check) | Third-party snapshots of Civil IoT STA | `flood_depth_kiang_box.csv` |
| Gridded rain | Substitutes: CMORPH CDR, ERA5 | `cmorph_cdr_8km30min_box.csv`, `era5_hourly_tp_box.csv` |
| Tide, Kaohsiung Harbour | Not found. Only one check value (peak 136 cm, NCDR) | - |
| Love River water level | Not found. Station names only (NCDR) | `station_metadata_sta.csv` (sensors in box, no river stage) |

## 0. Official files from history.colife.org.tw (primary data)

Source: https://history.colife.org.tw/ (Civil IoT history data service, NCHC).
License: Open Government Data License, version 1.0.

Flood depth
- File in the archive: `/水資源/水利署（與縣市政府合建）_淹水感測器/2024.tgz` (578975292 bytes).
  Daily zips 20240721 to 20240728. Station list: `station_水利署（與縣市政府合建）_淹水感測器.csv`.
- Output: `flood_depth_colife_official_box.csv`. 21 stations (16 in the box), 4386 records,
  local 2024-07-21 00:00 to 2024-07-28 23:59.
- The time stamp in the files is local time (UTC+8). Proof: with this reading, all 3593 kiang
  records match an official record with the same value. With a UTC reading, only 2650 match
  and 121 values differ (`scripts/compare_kiang.py`).
- Inside the kiang time window there are 3592 official records. Kiang misses only 4 of them.
- All 21 peak depths are the same in both sources (for example FL0002 144.0 cm at
  2024-07-25 11:59:03 local). So the kiang archive is a near-complete copy.

Rain
- Files in the archive: `/氣象/中央氣象署_雨量站/202407/rain_20240721.zip` to `rain_20240728.zip`.
  Columns include Past10Min and Past1hr. The time column is `DateTime` until 07-25 and
  `phenomenonTime` from 07-26; the format is the same.
- Output: `cwa_rain10min_colife_official.csv`. The same 14 stations as the Raingel file.
  1142 records for each station, every 10 min.
- Check against Raingel (`scripts/extract_rain.py`): Past1hr at HH:00 equals the Raingel value at
  HH:00 for 1992 of 1993 hours. One hour differs (467441, 2024-07-22 04:00 local: official 0.5 mm,
  Raingel 0.0 mm). So the Raingel value is the rain in the hour that ends at the time stamp.
  This confirms the assumption in section 1.
- The sums of Past10Min from 07-23 00:10 to 07-27 00:00 local are equal to the Raingel totals:
  C0V700 625.0 mm, C0V490 620.0 mm, C0V690 439.0 mm, 467441 789.5 mm.
  Each station has 573 of 576 records in that window.
- Max 10-min rain: C0V700 17.5 mm, C0V490 18.0 mm, C0V690 11.5 mm, 467441 26.5 mm.

Not in the archive
- No regional drainage or river water level station of the archive is within 3 km of the box.
  So the Love River stage is still missing.
- The archive has no tide data in the weather or water folders that I listed.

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

## 2a. Cross-check of the flood depth data (2026-12-28)

Archi cannot open the Civil IoT site. So I checked the kiang archive in two other ways.

Check 1: the archive against the live Civil IoT API (script `scripts/compare_live.py`).
- I took 224 kiang snapshots from 2026-12-27 to 2026-12-28. I took the live observations of the
  same 24 datastreams from `sta.colife.org.tw` (2026-12-21T15:25Z to 2026-12-28T13:15Z).
- Result printed by the script: 1071 matched (station, time) pairs, 0 value differences.
- 164 snapshot values have no live match. Most are at 2026-12-27T04:00Z. Cause not checked.
- Limit: all 1071 matched values are 0 (dry weather). So the check confirms the station identity
  and the time stamps. It does not test wet values.

Check 2: peak depths against NCDR 113年凱米颱風災情彙整報告, table 3.1.6.1
("愛河流域淹水感測站淹水深度超過 50 公分列表"). I read the table as text through a web reader.
The rows are split in the text, so the pairing of sensor and depth is my reading, not certain.
- Gushan list (NCDR): 58, 84, 60, 52, 52, 124 cm. Kiang peaks: RV1049 58.0, RV1056 84.5,
  FL0069 60.3, FL0081 52.5, FL0074 52.1, FL0026 124.0. All six agree to the whole cm.
- Sanmin list (NCDR): 57, 54, 144, 94, 70, 70, 134, 61 cm. Kiang peaks: FL0002 144.0,
  RV1050 70.6, RV1053 70.2 (or RV1058 69.6). These agree.
- FL0003 (民族巷1之1號): kiang 136.0 cm. NCDR table may give 134 cm; the NCDR text says
  "最大淹水深度高達 140 公分" for 民族巷. This 2 cm difference is not resolved.
- The NCDR values 57, 54, 94 and 61 have no partner in my box list. Guess: those sensors are
  outside the box. Test: the NCDR station names, from the PDF itself.
- So the 144 cm at FL0002 is a real reported value, not an archive error. It can still be sensor
  saturation or a local low point. Not checked.

Check 3: timing. Most sensor peaks are at 02-04 UTC on 07-25 (10-12 local). The gauge peak at
C0V700 and C0V490 is in the hour that ends at 10:00 local. This is consistent.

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

### Search of 2026-12-28 (overnight task)

- Kaohsiung WRB web site (now allowlisted): the water information page links only to real-time
  services (https://wrbswi.kcg.gov.tw/SFC/RtHydroMobile, fhy.wra.gov.tw). No history files.
- data.gov.tw lists the CWA tide datasets (潮位統計, 潮汐預報, 海象監測資料). Their files are on
  opendata.cwa.gov.tw (not allowlisted). They are statistics, forecasts or recent data; the
  10 min history for 2024-07 is in CODIS.
- data.gov.tw also lists "高雄商港海氣象資訊" (IOT harbour station, XML at isohe.ihmt.gov.tw)
  and the IOT report "商港潮位觀測與統計分析" (PDF at www.motc.gov.tw, with a tidal analysis of
  Kaohsiung harbour). Both hosts are not allowlisted. The report can give harmonic constants
  for an astronomical tide prediction (no surge).
- Status: still missing. The constant sea level stays.

### Tide statistics of 2026-12-29 (official, no time series)

- File: `cwa_tide_stats_1486.json`, from `python tools/cwa.py tide-stats 1486 <out>`
  (CWA open data C-B0052-001, 海象氣候統計; file sent 2026-03-11). Station 1486 高雄潮位站,
  lat 22.61, lon 120.29, datum TWVD2001 (the same datum as the DTM).
- July 2024: highest high water 1.340 m, mean high water 0.884 m, mean tide level 0.466 m,
  mean low water 0.132 m, mean tidal range 0.751 m, highest astronomical tide 1.087 m.
- 1.340 m is also the highest July value of 2006-2025. So the NCDR "136 cm" peak is most
  likely this value in TWVD2001. The model runs with 1.36 m are 0.02 m above it.
- The surge at the peak was at least 1.340 - 1.087 = 0.25 m, if the peak came at the highest
  astronomical tide of the month. This is a lower bound, not a measured surge.
- CODIS has no tide series for the public: its API returns an empty body for tide stations
  (`tools/cwa.py` docstring). The Love River stage stays missing; Archi decided not to wait
  for an official request (2026-12-29).

## 5. OpenStreetMap bridges and waterways

- File: `osm_bridges_box.csv`. 254 ways (202 with a `bridge` tag, 52 with a `waterway` tag)
  in lat 22.6165-22.6615, lon 120.280-120.3285. Columns: osm_way, role, kind, name, tunnel,
  xy_twd97 (points "x y" in EPSG:3826, separated by ";").
- Source: Overpass API (overpass-api.de), query in `bridges.py` (QUERY), OSM base time
  2026-12-28T17:22:21Z. The direct connection from the cloud failed (tunnel closed), so the
  query went through the Apify web-fetch connector. `bridges.py fetch` converted the answer.
- Licence: (c) OpenStreetMap contributors, ODbL 1.0. OSM is a volunteer map; it can miss
  bridges, and the data is from 2026, not from 2024.

## Scripts

`scripts/` holds the extraction scripts as they ran. They use absolute paths under `/tmp/kaemi/`.
They are a record, not a pipeline. `extract_citwater_wide.py` uses a coarse lon/lat filter; the
exact TM2 box filter was applied after it.
