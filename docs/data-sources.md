# Data sources

Reference list of data sources for the projects. Record the commit or the access date when you use one.

| Source | Data | Status | Notes |
|---|---|---|---|
| [Raingel/historical_weather](https://github.com/Raingel/historical_weather) | CWA station data (hourly and daily rain, temperature and more), rebuilt from CODIS | Preferred for weather data. Approved by Archi on 2026-12-28 | Third-party. No license file. CWA data: Open Government Data License 1.0. Time stamp is local time (UTC+8); check the hour-ending convention. |
| [kiang/cit_water](https://github.com/kiang/cit_water) | 10-minute git snapshots of Civil IoT flood depth sensors | Usable with care | Third-party, MIT. Matches the live Civil IoT API (see `projects/flood-sim/events/kaemi/DATA_SOURCES.md`). Snapshots can miss short peaks. |
| [NOAA CMORPH CDR](https://noaa-cdr-precip-cmorph-pds.s3.amazonaws.com/) | Gridded rain, 8 km, 30 min | Fallback or check only | Public domain. Smooths storm peaks strongly. |
| ERA5 (gs://gcp-public-data-arco-era5) | Gridded rain, 0.25 deg, hourly | Fallback or check only | Copernicus licence. |
| history.colife.org.tw | Civil IoT monthly archives | Not used | Expired TLS certificate (2026-11-21). Archi decided not to use it. |
