# Event inventory for calibration and validation (Kaohsiung box)

This folder lists rain events in the study box from 2019 to 2025.
It joins each event with the Civil IoT flood sensors in the box.
It supports the choice of calibration and validation events. The model and its README do not change.

## Files

- `screen_rain.py`: finds rain events in the Raingel copies of CWA CODIS hourly data
  (C0V700 and C0V490, box mean). An event has max 1 h >= 30 mm or total >= 130 mm.
  Events are split by 12 dry hours. Output: `rain_events.csv` (47 events).
- `extract_year.py`: reads one yearly Civil IoT flood-sensor archive (history.colife.org.tw)
  and keeps the 21 sensors in `box_ids.csv` (16 in the box).
- `event_sensors.py`: per event, the window is start - 6 h to end + 24 h.
  Output: `event_sensors.csv` (sensors reporting, sensors >= 10 cm and >= 30 cm, max depth).

## Usage

```bash
python -I screen_rain.py RAWDIR > rain_events.csv          # RAWDIR: <ID>_<year>.csv from Raingel
python -I extract_year.py box_ids.csv ARCHIVE flood_YEAR.csv  # about 8 min per year
python -I event_sensors.py rain_events.csv box_ids.csv flood_20*.csv > event_sensors.csv
```

## Findings (printed by the scripts)

- Usable years: 2023-06 to 2025-10. Before that, 0 to 7 box sensors report, and the archive
  misses 2020-01 to 2020-06 and 2022-01 to 2022-07.
- Only two events have box sensors above 50 cm: Gaemi 2024-07 (144.0 cm, 14 sensors >= 10 cm)
  and Krathon 2024-09-30 (78.0 cm, 12 sensors >= 10 cm). All other events stay at or below 31.4 cm.
- 2023-06-04: box max 1 h rain 52.2 mm, max sensor depth 4.1 cm.
- Krathon: FL0003 reads 0 during the whole event (136 cm in Gaemi). Possible sensor fault. Not checked.
- 2021-07-30 to 08-09: 1100.5 mm of rain, max sensor depth 3 cm (4 sensors). Not checked.
