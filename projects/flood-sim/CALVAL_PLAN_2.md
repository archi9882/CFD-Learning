# Calibration and validation plan, round 2: sewer sink with outfall backwater (written before the runs)

This file fixes the method before any round 2 model run. It was committed before the runs
(see the git history). Round 1 is in `CALVAL_PLAN.md`. Its results stay as they are.

## Why round 2

Round 1 failed (PR 32, PR 33). The best constant sink was 15 mm/h for Gaemi and 40 mm/h for
2025-07-06. The model flooded 8 to 11 sensors in each no-flood event.
Hypothesis (a guess): the sewers drain less when the river is high. Gaemi was long, and the Love
River was high. The short convective events had a low river, so the sewers drained more.
A constant sink cannot show this. The backwater rule can.

## Important limit: this validation is not blind

The round 1 validation results caused this model change. So the six validation events are not
independent of the model choice any more. A pass in round 2 is weaker evidence than a pass in a
blind test. A blind test needs new events that nobody looked at (for example events after 2025-10).

## Model change (the only change)

`event.backwater_sink`. Each street cell drains to its nearest river cell (the outfall).
A pipe that runs full carries Q ~ sqrt(dH) (energy equation with loss K v^2 / 2g). So:

    I = I0 * sqrt(clip((E - eta_r) / (E - z_out), 0, 1))   when eta_r > z_out
    I = I0                                                  when eta_r <= z_out

- E = z + h: water level at the street inlet [m TWVD2001].
- eta_r: model river level at the outfall cell [m TWVD2001].
- z_out = 0.6 m: the assumed sea level. Assumption: the outfalls drain freely at the normal tide.
- I0 = q_s: the sink rate at a free outfall. It is still the only free parameter.

Assumptions that a pipe network map would check: nearest river cell = outfall; one z_out for all
outfalls; no flap gates; no pumps; no reverse flow from the river into the streets.

## Fixed settings (same as round 1)

Manning n = 0.03, constant sea level 0.6 m TWVD2001, no sink in the river network, 10 min rain from
the 14 CWA gauges, run windows from `events/events.json`, street-level model value (`level_series`).

## Calibration

- Events: kaemi and ev20250706 (same as round 1).
- Grid: q_s = 15, 20, 30, 40, 50, 65 mm/h. The grid is wider than in round 1, because the round 1
  best value for ev20250706 was at the grid edge (40). 65 mm/h is near the 5-year design rate
  (64.5 mm/h, `event.design_rate`). The result is one of these values (no interpolation).
- Objective: the same pooled street-level peak MAE over all reporting sensors of both events.
- Stationarity check: the same (best q_s of each event alone; fail if they differ by more than 10 mm/h).

## Validation

Same six events, same pass criteria as `CALVAL_PLAN.md` (Archi kept them on 2026-12-30):
P1 depth (half of the sensors within 0.10 m), P2 flooded or not (POD >= 2/3, FAR <= 1/2),
no-flood events at most 1 false alarm, and 2 of 3 events of each kind. Parameters do not change
after the validation runs.

## Test of the hypothesis (reported, decided before the runs)

The backwater hypothesis is supported only if all of these are true:
1. The best q_s of the two calibration events are closer than in round 1 (25 mm/h apart).
2. The highest outfall river level in Gaemi is clearly above that in ev20250706.
3. The no-flood events have fewer false alarms than in round 1 (8 to 11 each).

If 1 is false, the backwater rule does not explain the difference between the events.

## Reported in addition

Sink volume / rain volume of each run, the outfall peak level of each sensor, the centre-cell
metrics, and Krathon without FL0003.
