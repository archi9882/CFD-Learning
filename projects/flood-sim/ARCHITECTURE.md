# Flood simulator: architecture

This file explains how the flood simulator is built and why.
Read it before you read the code. It answers three questions:

1. What are the blocks, and what is the job of each block?
2. How do the blocks connect, and why do they connect that way?
3. Which decisions shape the result, and what evidence supports each decision?

The numbers in this file come from `HANDOFF.md` and the README. The README is the source.

## 1. The product in one paragraph

The user is an urban planner (decision of Archi, 2026-12-23). The planner compares two
scenarios, for example with and without a detention pond. The simulator takes a terrain,
a rain event and a sea level. It gives the flood depth on a 20 m grid over a 5 km x 5 km box
in Kaohsiung (Sanmin, Love River basin). Flood sensors in the box measure the real depth.
The simulator must agree with these sensors before a planner can trust a scenario difference.

## 2. The blocks

The project has five layers. Each layer uses only the layers below it.

```mermaid
graph TD
    D["Data<br/>events/, inputs/, tools/cwa.py"] --> S["Site model<br/>catchment.py, event.py bed + forcing, bridges.py"]
    S --> C["Solver core<br/>swe2d.py, swe2d_numba.py"]
    C --> O["Observation operator<br/>event.py level_series, metrics.py"]
    O --> K["Calibration and validation<br/>calval.py, CALVAL_PLAN.md"]
    V["Verification<br/>cases.py, analytic.py, verify*.py, anuga_check.py, ea_*.py, test_core.py"] --> C
    G["Gateway<br/>golden/, ../../gateway/"] --> V
    G --> O
```

| Layer | Files | Job | It must not know about |
|---|---|---|---|
| Data | `events/`, `inputs/`, `../../tools/cwa.py` | Download and clean rain, sensor and terrain data. Times in UTC. | The model |
| Site model | `catchment.py`, `event.py` (bed and forcing part), `bridges.py` | Turn raw data into model inputs: bed `z`, rain `R(t, x, y)`, sea level, sink `I`. | How the solver computes fluxes |
| Solver core | `swe2d.py`, `swe2d_numba.py` | Solve the shallow water equations on any grid. | Kaohsiung, sensors, typhoons |
| Observation operator | `event.py` (`probe_series`, `level_series`, `score`), `metrics.py` | Turn model cells into the quantity that a sensor measures. Compute the errors. | How the parameters were chosen |
| Calibration and validation | `calval.py`, `CALVAL_PLAN.md` | Choose the free parameter on some events. Test it on other events. | Solver internals |
| Verification | `cases.py`, `analytic.py`, `verify*.py`, `anuga_check.py`, `ea_*.py`, `test_core.py` | Prove that the solver core solves the equations correctly. | Real sites |

### Why the core is separate from the site

The solver core knows nothing about Kaohsiung. So the verification tests (dam breaks, lake at
rest, EA benchmarks) test the same code that runs the typhoon. If the site code were inside the
solver, a test on a flat channel would not cover the code that runs on the real terrain.

This split also makes a second site cheap. The generalisation roadmap counts 22 site-specific
items. All of them are in the site model and data layers, not in the core.

### Why the observation operator is a separate block

A sensor measures the depth above the road at one point. The model gives the mean depth of a
20 m x 20 m cell. These are different quantities. A cell can hold a drain or a canal, so its
bed is far below the street. The operator `level_series` converts the model to the sensor
quantity: street level = median bed of the 3 x 3 cells, model level = highest water surface of
the wet cells among them, depth = level minus street level.

If this conversion is wrong, a correct solver gives a wrong comparison. So it is a model in
its own right, and it has its own tests (`test_metrics.py`).

### Why calibration is a separate block with a plan file

Finding F1 (`docs/FINDINGS.md`): the first sink rate was fitted on the same sensors that
were then called "validation". The fix is structural. `CALVAL_PLAN.md` fixes the free
parameter, the events and the pass criteria before any run. `calval.py` only applies the plan.
The git history shows that the plan came first.

## 3. One event run, step by step

This is the path of `python event.py event <name> <sewer_mm_h>` (function `gaemi`).

| Step | Function | Input | Output | Units |
|---|---|---|---|---|
| 1 | `catchment.read_moi` | MOI 20 m LiDAR DTM crop | bed `z`, 250 x 250 cells | m TWVD2001 |
| 2 | `event.condition_bed` (calls `river_network`) | `z`, level 0.8 m | model bed `zc`, river mask `wet` | m |
| 3 | `event.tidal_cells`, `fill_from` | `zc`, sea level | edge cells with forced level, initial water `h0` | m |
| 4 | `event.gaemi_rain10`, `rain_field` | 14 CWA gauges, 10 min depths | function `rain(t)` on the grid (inverse distance squared) | m/s |
| 5 | `event.simulate` | sink rate | sink field: `q_s` outside the river, 0 in the river | m/s |
| 6 | `swe2d.run` | all of the above | `h_max`, arrival time, probe series, volume budget | m, s, m^3 |
| 7 | `event.level_series` | probe series around each sensor | model depth above street level | m |
| 8 | `metrics.compare` | model and sensor series | peak error, CSI, POD, FAR, arrival error | m, h |
| 9 | `event.dump_json`, `replot` | results | `results/event_<tag>.json`, figure | |

Inside step 6, each time step does this (`swe2d.step`, order 2):

1. Reconstruct `h`, `eta = h + z`, `u`, `v` at each face with the minmod limiter.
2. Compute the HLL flux at each face (`hll`, `_face_fluxes`). Hydrostatic reconstruction
   keeps a lake at rest exactly at rest.
3. Update with the flux divergence and the bed source (`_rhs`), then apply friction
   semi-implicitly (`_friction`). Do this twice (Heun) and average.
4. Add rain. Remove the sink, but never more water than the cell holds.
5. If any depth is negative, discard the step and repeat it with `dt / 2`.
6. Set the water level in the tidal cells (`stage`). Count every volume in the budget.

The budget closes: `mass_error = V_end - (V_start + rain + inflow - sink + boundary + stage)`.
Gate 1 shows that it is at round-off level.

## 4. Decision nodes

Each row is a point where the design could go another way. The column "Reverse if" says
which result would make the decision wrong. A "Why" marked (r) has no written record from the
time of the decision. It is a reconstruction by Claude. Ask for the evidence before you trust it.

### Solver core

| Decision | Options | Choice | Why | Evidence | Reverse if |
|---|---|---|---|---|---|
| Write an own solver | ANUGA, HEC-RAS, own | Own finite volume solver; ANUGA as a cross-check | (r) Full control of every term; learning; ANUGA gives an independent check | Gate 2c: the difference to ANUGA falls with refinement | The own solver cannot pass a benchmark that ANUGA passes |
| Flux | Roe, HLL, HLLC | HLL | (r) Simple and robust at wet/dry fronts. HLLC adds the contact wave, which matters only for a tracer or shear | Gate 2a dam breaks converge | A tracer or a shear layer becomes important |
| Bed slope | Plain source term, hydrostatic reconstruction | Hydrostatic reconstruction | A plain source term makes a lake at rest move | Gate 1: lake at rest at round-off | |
| Order | 1, 2 | 2 (minmod, Heun) | Order 1 gives about half the correct depth for thin rain films when `S dx / h > 1`, which is normal on a 20 m grid | `verify_rain_slope.py`: 0.5% error with order 2 on 20 m to 1.25 m grids | |
| Friction | Explicit, semi-implicit with new speed, semi-implicit with old speed | Semi-implicit with the speed at the start of the stage, inside each stage | Explicit friction is unstable in thin water. With the new speed, the steady state depends on `dt` | Gate 2b: friction decay and uniform flow exact | |
| Positivity | Smaller CFL, step halving | CFL 0.25 and step halving | A front into a dry cell moves at `u + 2c`, faster than the CFL estimate | `halvings` count in every run JSON | Halvings become frequent and slow the run |
| Speed | NumPy only, Numba, GPU | Numba by default, NumPy as the reference | 6 to 7.5 times faster on 4 cores; the reference stays readable | `test_core.py`: same result to 1e-12 | A spatial Manning `n` is needed (Numba needs a uniform `n`) |
| Units | Nondimensional, SI | SI | Manning `n` and rain data are dimensional | Froude similarity test covers `H_DRY`, the only constant with hidden units | |

### Site model

| Decision | Options | Choice | Why | Evidence | Reverse if |
|---|---|---|---|---|---|
| Terrain | Copernicus DSM, MOI DTM | MOI 20 m DTM | A DSM includes buildings and trees. They make false walls | Copernicus: 363 mm of closed depressions over the box | |
| River bed | Raw DTM, carve | Carve bridge cells (least excess-height path) | LiDAR sees bridge decks; they cut the river into closed ponds | `bridges.py`: of 114 carve cells, 12 are near no OSM bridge or waterway | A cross-section survey shows another channel |
| Box edges | Wall, open, outflow | Outflow | The "open" side took water in where the bed rises out of the box | 1.8e7 m^3 inflow in the first 1 h test run | |
| Sea level | Tide series, constant | Constant 0.6 m (assumption) | No tide series is reachable from the cloud | 1.36 m instead of 0.6 m changes riverside peaks by +0.10 to +0.13 m | A tide series arrives |
| Sewers | Pipe network, uniform sink | Uniform sink `q_s`, not in the river | No pipe data. A sink is the simplest model with one parameter | Before the river exclusion, the sink removed more water than the rain gave | Validation fails for structural reasons (see below) |
| Rain | One gauge, inverse distance, radar | Inverse distance squared, 14 gauges, constant in each 10 min | Gauges are the only official 10 min data | 10 min rain agrees with the CODIS hourly archive within 1 mm per hour | |

### Observation and calibration

| Decision | Options | Choice | Why | Evidence | Reverse if |
|---|---|---|---|---|---|
| Model value at a sensor | Centre cell, deepest of 3 x 3, street level | Street level (main), the other two reported | A cell can be a drain. The sensor measures above the road | Three values in every result JSON | |
| Flood threshold | Several | 0.10 m | Same as `metrics.py` and the WAPUG depth band | | Planners use another threshold |
| Free parameters | Many, one | One: `q_s`. Manning `n` and sea level fixed | (r) Few events. More parameters would fit noise | `CALVAL_PLAN.md` | |
| Pass criteria | After the run, before the run | Before the run, borrowed from WAPUG (sewer models) | F1: a criterion after the run cannot fail | Plan committed before the runs | |

## 5. What the current result says about the architecture

Calibration on Gaemi and 2025-07-06 gives `q_s` = 15 mm/h. But Gaemi alone gives 15 mm/h
and 2025-07-06 alone gives 40 mm/h. The validation with `q_s` fixed fails: 0 of 3 flood
events and 0 of 3 no-flood events pass. The model floods 8 to 11 sensors in each no-flood event.

This is not a parameter problem. One constant sink cannot fit two events, and no value of it
passes. So the weak block is the sewer model in the site layer, not the solver core.
The solver core passed every verification gate.

The weak links, in the order that they can change the result (a judgment, not measured):

1. Sewer model: one constant sink for the whole city, no backwater at the outfalls.
2. Sea level: a constant, not a tide series.
3. River channel: depth below the LiDAR water surface is unknown; carve cells are a guess.
4. Rain field: 14 gauges, no radar.
5. Grid: 20 m cells cannot show streets and buildings.

## 6. Where errors came in (history)

Each item shows a block where an error entered and the check that found it.

| Error | Block | Found by |
|---|---|---|
| Order 1 gives half the depth of a thin rain film | Solver core | `verify_rain_slope.py` against a kinematic-wave solution |
| Friction steady state depends on `dt` | Solver core | Gate 2b, uniform flow |
| Open box edge takes water in | Site model | Volume budget (`boundary` term) |
| Sink drains the river channel | Site model | Volume budget: sink > rain |
| Calibration called validation | Calibration | Archi (FINDINGS F1) |

The volume budget found two of the five errors. A budget term that is too large is a fast
first check after any site model change.

## 7. Module graph (generated)

`python tools/import_graph.py write projects/flood-sim` writes this block from the code.
Gate A warns when it differs from the code. An arrow A --> B means that A imports B.

<!-- import-graph:start -->
```mermaid
graph LR
    analytic
    anuga_check --> cases
    anuga_check --> swe2d
    bridges --> catchment
    bridges --> event
    calval --> event
    cases --> swe2d
    catchment
    ea_dambreak --> ea_tests
    ea_dambreak --> swe2d
    ea_tests --> swe2d
    event --> catchment
    event --> metrics
    event --> swe2d
    metrics
    swe2d --> swe2d_numba
    swe2d_numba
    verify --> analytic
    verify --> cases
    verify --> swe2d
    verify_friction --> swe2d
    verify_rain_slope --> swe2d
```
<!-- import-graph:end -->
