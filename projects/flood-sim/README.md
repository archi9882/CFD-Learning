# Flood simulator, version 1: solver core

This project builds a flood inundation simulator for urban planners.
Planners ask "what happens if this rain falls?" and compare two scenarios.
The plan is in the blueprint (claude.ai artifact "洪水模擬器架構藍圖").

This folder holds step 1 of the plan: the solver core and its first verification gates.
There is no FNO, API, Docker or real terrain yet.

## Governing equations

The solver uses the 2D shallow water equations in conservative form.

```
dh/dt    + d(hu)/dx             + d(hv)/dy             = R - I
d(hu)/dt + d(hu^2 + g h^2/2)/dx + d(huv)/dy            = -g h dz/dx - g n^2 |U| u / h^(1/3)
d(hv)/dt + d(huv)/dx            + d(hv^2 + g h^2/2)/dy = -g h dz/dy - g n^2 |U| v / h^(1/3)
```

The first equation is mass conservation. The other two are momentum conservation.
h is depth, (u, v) is the depth-averaged velocity, z is bed elevation, n is Manning roughness.
R is rainfall and I is infiltration.

Assumptions:

- Pressure is hydrostatic. Vertical acceleration is negligible.
- Velocity is averaged over the depth.
- The bed slope is small. The bed does not erode.
- Units are SI. Manning n and rainfall data are dimensional, so we do not nondimensionalize.

## Method

| Part | Choice | Why |
|---|---|---|
| Space | First-order finite volume, uniform grid | Mass is conserved by construction: each face flux leaves one cell and enters its neighbour. |
| Face flux | HLL Riemann solver | It captures shocks (dam breaks, hydraulic jumps) and handles dry fronts. |
| Bed slope | Hydrostatic reconstruction (Audusse et al. 2004) | It balances pressure and bed slope exactly. A lake at rest stays at rest, also with dry islands. |
| Time | Explicit Euler, CFL 0.45 (2D summed form) | Simple. The limit keeps h >= 0. |
| Friction | Semi-implicit Manning | Friction can only slow the flow. It cannot reverse it in thin water. |
| Rain, infiltration | Added after the flux step | Infiltration cannot remove more water than the cell holds. |

The solver records every volume that enters or leaves: rain, infiltration, boundary flow.
It also counts any negative depth that it clips to zero. It does not hide that volume.

## Results

All numbers come from `results/verification.json`. Run `bash run_all.sh` to make them again.

### Gate 1: conservation and lake at rest

| Test | Set-up | Result |
|---|---|---|
| Lake at rest | Bumpy bed, water level 0.5 m, 9.9% of cells dry, 600 s | max speed 6.6e-16 m/s; max water level change 5.6e-17 m |
| Closed basin | Dry at start, 50 mm/h rain for 30 min, 64 x 48 cells of 20 m | relative volume error 1.2e-16 |
| Open slope | Rain 80 mm/h, infiltration 10 mm/h, open east side | relative volume error 3.3e-16 |

The clipped volume is zero in all three tests.
The errors are at machine precision (about 1e-16), so gate 1 passes.

A mutation check makes sure that the lake test can fail.
The test removes the bed from the flux calculation. Then the lake starts to move (speed > 1e-3 m/s), and the test detects it.
A test that cannot fail proves nothing.

![Lake at rest](figures/1_lake_at_rest.png)
![Rain on a closed basin](figures/2_rain_basin.png)

### Gate 2a: analytic dam breaks

Set-up from SWASHES (Delestre et al. 2013): 10 m channel, dam at 5 m, upstream depth 0.005 m, t = 6 s.
Ritter has a dry bed downstream. Stoker has 0.001 m of water downstream.

| nx | Ritter L1 error [m^2] | Stoker L1 error [m^2] |
|---|---|---|
| 100 | 4.713e-04 | 5.938e-04 |
| 200 | 3.116e-04 | 3.522e-04 |
| 400 | 2.004e-04 | 2.038e-04 |
| 800 | 1.259e-04 | 1.161e-04 |
| 1600 | 7.813e-05 | 6.661e-05 |
| 3200 | 4.995e-05 | 3.716e-05 |

Observed order: Ritter 0.60 to 0.69, Stoker 0.75 to 0.84.
The scheme is formally first order, but these solutions have a shock or kinks.
First-order schemes converge more slowly than order 1 in L1 at such points.
The error falls steadily, so the solver converges to the exact solution.

The Ritter dry front lags the exact front. At nx = 400 the last cell with h > 1e-5 m is at x = 7.11 m. The exact front is at x = 7.66 m.
First-order schemes are diffusive at a dry front, and the depth there is very small.
For flood maps this matters: a coarse grid can report a later arrival time at the wet/dry edge.

![Dam break profiles](figures/3_dambreak_profiles.png)
![Grid convergence](figures/4_dambreak_convergence.png)

### Speed

The NumPy version makes 5.3e6 to 5.4e6 cell updates per second on a 250 x 250 grid (100 steps, this cloud machine).
Three runs gave 5.37e6, 5.33e6 and 5.44e6. The JSON file holds the last run.
The blueprint case (5 x 5 km, 20 m cells, 6 h) needs about 62,500 x 17,800 = 1.1e9 updates.
That is about 3.4 to 3.5 minutes. This is an estimate, not a measurement of the full case.
If planners must have an answer in 2 minutes, accelerate the solver (Numba) first. An FNO is not necessary for this.

## An error that I found in my own output

The first version of `analytic.py` had a wrong Stoker relation. One factor `(cm^2 - g hR)` was not squared.
The grid study showed it: the error did not fall with refinement (0.00196 at nx=100, 0.00174 at nx=800).
The analytic profile also lost 4% of the water, but the solver kept all of it.
So the reference was wrong, not the solver. The fix matches the SWASHES formula, and the analytic mass is now correct.
Lesson: check the reference against a conservation law before you use it to judge a model.

## Limits and parts not verified

- Friction is not verified against an analytic case yet (for example, a steady flow on a slope).
- Gates 2b to 2d are open: Environment Agency 2D tests, ANUGA cross-check, a real event.
- The terrain in gate 1 is synthetic. No real DTM is in this project yet.
- First order only. Shocks and dry fronts spread over several cells.
- The speed number comes from one run on one machine.
- No sewer, no buildings, no 3D effects near breaches. See the blueprint.

## Files

| File | Content |
|---|---|
| `swe2d.py` | Solver core |
| `analytic.py` | Ritter and Stoker solutions |
| `cases.py` | Gate 1 cases |
| `test_core.py` | Automatic tests (pytest) |
| `verify.py` | Grid study, figures, `results/verification.json` |
| `run_all.sh` | Runs all of the above, under 1 minute |
