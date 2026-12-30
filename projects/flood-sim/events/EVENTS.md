# Calibration and validation events (Kaohsiung box)

The event list and the roles come from the event inventory (PR 29, report
https://claude.ai/artifact/1uWzQyyhUiEzJwh9RkzRzu). Archi chose these defaults on 2026-12-29.
The run window of each event is in `events.json`. The rule is in `build_events.py`.

| Event | Role | Window (local) | Hours |
|---|---|---|---|
| kaemi (Typhoon Gaemi) | calibration | 2024-07-24 20:00 | 20 |
| ev20250706 | calibration | 2025-07-06 11:00 | 20 |
| krathon (Typhoon Krathon) | validation, flood | 2024-10-03 01:00 | 20 |
| ev20250826 | validation, flood | 2025-08-26 15:00 | 9 |
| ev20230915 | validation, flood | 2023-09-15 16:00 | 9 |
| ev20230604 | validation, no flood | 2023-06-04 12:00 | 16 |
| ev20240707 | validation, no flood | 2024-07-07 16:00 | 8 |
| ev20241115 | validation, no flood | 2024-11-15 18:00 | 14 |

The names of the events with a date are not checked against the CWA typhoon database.

## Sources

Both sources are history.colife.org.tw (Civil IoT history, Open Government Data License 1.0).
The TLS certificate of the host expired. `colife_history.py --pin-expired-cert` accepts only the
one known certificate (see `kaemi/DATA_SOURCES.md`).

- Rain: daily zips `/氣象/中央氣象署_雨量站/YYYYMM/rain_YYYYMMDD.zip`, the same 14 gauges as Gaemi.
  The 2023 files have another format (`MIN_10`, `RAIN`, `-998`). See `build_events.py`.
- Flood depth: yearly archives of `/水資源/水利署（與縣市政府合建）_淹水感測器/`, cut to the 21 sensors of
  `flood_sensors_box.csv` by `extract_year.py` (about 8 min per year).
- Each event file covers the run window plus 24 h on each side.

## Checks

`python events/check_rain.py RAINGEL_DIR` sums the 10 min rain into hours for C0V700 and C0V490 and
compares with the CODIS hourly archive (Raingel copy). Result (2026-12-29):

- All event hours agree within 1 mm, except one hour of Krathon (2024-10-02 01:00 local:
  10 min sum 0.5 mm, CODIS 2.0 mm, both gauges). This hour is before the Krathon run window.
- The 2023 events agree to 0.0 mm. So the reading "-998 means no rain" is consistent with CODIS.

## Sensors that report

| Event | Box sensors with records |
|---|---|
| ev20250706, ev20250826 | 12 of 16 |
| ev20230915, ev20230604 | 11 of 16 |
| krathon, ev20240707, ev20241115 | 16 of 16 |

Known issue: in Krathon, FL0003 reads 0 cm for the whole event. It read 136 cm in Gaemi.
It can be a sensor fault. The main validation result keeps it (decided before the runs).
