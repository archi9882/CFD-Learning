# Flood simulator: terms used in the results

This file defines each term in the step 3 tables, figures and JSON files.
The "Code" column gives the function that computes the value. If a definition here and the code
differ, the code is correct and this file has an error.

## Observed data

| Term | Definition | Unit | Code |
|---|---|---|---|
| Sensor | A Civil IoT flood sensor (Water Resources Agency, built with the city). One point on a road. | - | `events/*/flood_depth_colife_official_box.csv` |
| Observed depth | The sensor value "淹水深度": water surface above the road surface at the sensor point. About every 10 min when wet, about every 1 h when dry. The measuring method and the accuracy are not checked. | m (file: cm) | `event.gaemi_sensors` |
| Reporting sensor | A box sensor with at least one record in the run window. Other sensors are left out of all metrics. | - | `event.score` |
| Observed peak | The highest observed depth in the run window. A short peak between two records can be missed. | m | `metrics.peak` |
| Box | The study area: TWD97 x 176000-180980 m, y 2502000-2506980 m (250 x 250 cells of 20 m). | - | `catchment.BOXES` |
| Box-mean rain | Rain depth over the run window, averaged over all box cells (inverse distance squared from 14 CWA gauges). | mm | `event.res_rain_mm` |

## Model values at a sensor

| Term | Definition | Unit | Code |
|---|---|---|---|
| Cell | One 20 m x 20 m grid cell. The model depth is the mean depth of the cell. | - | `swe2d.py` |
| Centre cell | Model depth h in the cell that holds the sensor coordinates. | m | `event.probe_series` |
| Best of 3 x 3 | The deepest of the 3 x 3 cells around the sensor. Shown only in the JSON files. | m | `event.probe_series` |
| Street level (main value) | Ground z_g = median bed of the 3 x 3 cells. Water level = highest h + z of the wet cells (h > 0.01 m) in the 3 x 3 cells. Depth = max(level - z_g, 0). Reason: a cell can be a drain or canal with a bed far below the road. I chose this value after I saw the Gaemi data. | m | `event.level_series` |
| Model peak | The highest model value (centre cell or street level) in the run window, saved every 300 s. | m | `metrics.peak` |

## Comparison metrics

| Term | Definition | Unit | Code |
|---|---|---|---|
| Threshold | 0.10 m. A sensor is "flooded" when its peak is >= 0.10 m. | m | `metrics.compare` |
| H / M / F | Hits (observed and model flooded), misses (observed flooded, model not), false alarms (model flooded, observed not). | count | `metrics.contingency` |
| CSI | H / (H + M + F). 1 is perfect. | - | `metrics.contingency` |
| POD | H / (H + M): share of the flooded sensors that the model floods. | - | `metrics.contingency` |
| FAR | F / (H + F): share of the model floods that did not happen. | - | `metrics.contingency` |
| Peak bias | Mean of (model peak - observed peak) over the reporting sensors. Positive = model too deep. | m | `metrics.errors` |
| Peak MAE | Mean of the absolute peak error. | m | `metrics.errors` |
| Peak RMSE | Root mean square of the peak error. | m | `metrics.errors` |
| Within 0.10 m | Share of the reporting sensors with abs(model peak - observed peak) <= 0.10 m. | - | `calval.judge` |
| Arrival time | First time the depth reaches 0.10 m (linear interpolation between records). | s, h | `metrics.first_crossing` |
| Arrival bias | Mean of (model arrival - observed arrival), hits only. Negative = model too early. | h | `metrics.compare` |
| Peak time bias | Mean of (model peak time - observed peak time), hits only. | h | `metrics.compare` |
| Flooded area | Area of cells with model peak depth > 0.10 m (or > 0.30 m). | km^2 | `event.summary` |
| Mass error | Water volume change minus all inflows and outflows (rain, sink, edges, tide cells). A solver check. | m^3 | `swe2d.run` |

## Model settings

| Term | Definition | Unit | Code |
|---|---|---|---|
| Sewer sink q_s | A uniform loss rate in every cell outside the river network. It removes at most q_s from the water in the cell. It stands for sewers and pumps. | mm/h | `event.simulate` |
| Sea level | A constant water level in the tidal cells at the box edge. 0.6 m TWVD2001 in the calibration and validation. An assumption: no tide series. | m | `event.simulate` |
| Run window | t0 and length of each run. Rule: t0 = max(rain start - 2 h, peak hour - 14 h); end = min(rain end + 6 h, peak hour + 6 h). | h | `events/build_events.py`, `events/events.json` |
| Tag | Run name: `<event>_tide<sea level>_sewer<q_s>_r10`. `_r10` = 10 min rain. | - | `event.gaemi` |

## Calibration and validation

| Term | Definition | Code |
|---|---|---|
| Verification | Checks that the code solves the equations correctly (gates 1 and 2, mass error, the rerun after a code fix). | `verify*.py`, tests |
| Calibration | Choice of q_s from observed data. The fit to these events is expected and is not evidence that the model is right. | `calval.calibrate` |
| Validation | Comparison with events not used in the calibration, with all parameters fixed. Only this can fail. | `calval.validate` |
| Pooled peak MAE | Calibration objective: peak MAE over all reporting sensors of both calibration events together (street level). | `calval.calibrate` |
| Stationarity check | The best q_s of each calibration event alone. They must differ by <= 10 mm/h, else one constant sink does not fit both. | `calval.calibrate` |
| P1 depth | Flood event: at least half of the reporting sensors are within 0.10 m. | `calval.judge` |
| P2 flooded | Flood event: POD >= 2/3 and FAR <= 1/2. | `calval.judge` |
| Pass (flood event) | P1 and P2. | `calval.judge` |
| Pass (no-flood event) | At most 1 false alarm. | `calval.judge` |
| Validation pass | At least 2 of 3 flood events and at least 2 of 3 no-flood events pass (`CALVAL_PLAN.md`). | `calval.validate` |

## Figures

- `figures/14_event_<tag>.png`: left, model peak depth (blue, > 0.10 m) and observed peaks (dots, red scale).
  Right, the 8 sensors with the highest observed peak: black dots = observed depth, blue line = centre cell,
  cyan dashed line = street level. Time axis: hours after t0 (UTC).
- `figures/15_calval.png`: left, peak MAE (street level) against q_s. Right, model peak (street level)
  against observed peak for all sensors at q_s = 15 mm/h; open marks = calibration events; grey band = +-0.10 m.
