# Calibration and validation plan (written before the runs)

This file fixes the method and the pass criteria before any model run of the new events.
It was committed before the runs (see the git history). Archi must confirm the pass criteria.
The validation results are reported as they come out. The parameters do not change after the
validation runs, whatever the result.

## Model and fixed settings

- Model: `event.py` (2D shallow water, MOI 20 m DTM, conditioned Love River bed), order 2, Numba.
- Fixed for all events: Manning n = 0.03, constant sea level 0.6 m TWVD2001 (assumption: no tide
  series), sewer sink only outside the river network, 10 min rain from the 14 CWA gauges.
- Run windows: `events/events.json` (rule in `events/build_events.py`).
- Free parameter: the sewer sink rate q_s [mm/h]. Nothing else is tuned.

## Calibration

- Events: kaemi (Typhoon Gaemi, 2024-07) and ev20250706.
- Grid: q_s = 10, 15, 20, 25, 30, 40 mm/h. The result is one of these values (no interpolation).
- Model value at a sensor: depth above the local street level (`level_series`, the main value of
  the README step 3 table).
- Objective: the mean absolute error of the peak depth over all reporting box sensors of both
  events together (each sensor counts once).
- Sensors: all box sensors with at least one record in the run window. No sensor is removed.
- Stationarity check: also report the best q_s for each event alone. If the two values differ
  by more than 10 mm/h, the constant sink is not a good model. Then the plan says so in the README
  and still runs the validation with the joint value.

## Validation (parameters fixed at the calibrated q_s)

Threshold for "flooded": peak depth >= 0.10 m (same as `metrics.py`).

Flood events: krathon, ev20250826, ev20230915. An event passes if both are true:
- P1 depth: at least half of the reporting box sensors have |model peak - observed peak| <= 0.10 m.
- P2 flooded or not: POD >= 2/3 and FAR <= 1/2 (when the model floods no sensor, FAR is not
  defined and P2 fails if any sensor was observed flooded).

No-flood events: ev20230604, ev20240707, ev20241115. An event passes if the model gives at most
1 false alarm (a sensor with model peak >= 0.10 m and observed peak < 0.10 m).

The validation passes if at least 2 of the 3 flood events pass and at least 2 of the 3 no-flood
events pass. The 2-of-3 rule and the 0.10 m depth band come from the WAPUG code of practice for
sewer models (storm verification: depth within +-100 mm, criteria met in 2 of 3 events).
It is a borrowed standard, not one for surface flood models.

## Reported in addition (not part of pass or fail)

- The same metrics with the centre-cell model value.
- Krathon without FL0003 (it reads 0 cm for the whole event; possible sensor fault).
- Peak bias, CSI, arrival time bias for each event.
