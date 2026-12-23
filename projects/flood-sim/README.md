# Flood simulator, version 1: solver core and verification chain

This project builds a flood inundation simulator for urban planners.
Planners ask "what happens if this rain falls?" and compare two scenarios.
The plan is in the blueprint (claude.ai artifact "洪水模擬器架構藍圖").

This folder holds steps 1 and 2 of the plan: the solver core and its verification chain.
There is no FNO, API, Docker or real catchment yet.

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
| Space | Finite volume, uniform grid | Mass is conserved by construction: each face flux leaves one cell and enters its neighbour. |
| Face flux | HLL Riemann solver | It captures shocks (dam breaks, hydraulic jumps) and handles dry fronts. |
| Bed slope | Hydrostatic reconstruction (Audusse et al. 2004) | It balances pressure and bed slope exactly. A lake at rest stays at rest, also with dry islands. |
| Order (default 2) | Linear reconstruction of h, eta = h + z, u, v with minmod; Heun time steps | First order gives about half the correct depth for thin rain-fed films on 5-20 m grids. See gate 2b. |
| Time step | CFL 0.25 (order 2), 0.45 (order 1), summed 2D form | A step that gives h < 0 is repeated with dt/2. |
| Friction | Semi-implicit Manning, inside each time stage | It cannot reverse the flow. A steady state does not depend on dt. |
| Rain, infiltration | Added once per step | Infiltration cannot remove more water than the cell holds. |
| Point inflow | Mass source with zero momentum | Used for the EA inflow lines. |
| Open boundary | Zero gradient of h, u, v; the bed slope continues into the ghost cell | A uniform flow leaves without a false backwater. |

The solver records every volume that enters or leaves: rain, inflow, infiltration, boundary flow.
It also counts any negative depth that it clips to zero. It does not hide that volume.

## Verification chain

All numbers come from the JSON files in `results/`. Run `bash run_all.sh` to make them again.
Each gate must pass before the next gate means anything.

| Gate | Test | Reference | Result | Pass |
|---|---|---|---|---|
| 1 | Lake at rest with dry islands | Exact: u = 0 | max speed 3.9e-15 m/s | yes |
| 1 | Mass, closed and open basin with rain | Exact budget | relative error 3.6e-16, 4.4e-16 | yes |
| 2a | Ritter and Stoker dam breaks | Analytic (SWASHES) | error falls with refinement | yes |
| 2b | Friction decay | Exact ODE solution | round-off error | yes |
| 2b | Uniform flow on a slope | Manning normal depth | order 2: 6.6e-14 relative error | yes |
| 2b | Thin rain-fed film on a slope | Kinematic wave | order 2: 0.5% on every grid | yes |
| 2c | Rain on a hilly basin | ANUGA 4.2.0 | difference falls with refinement | yes |
| 2d | EA Test 4, flat floodplain | Report graphs (by eye) | peak depths within 0.01 m | yes |
| 2d | EA Test 2, depressions | Report graphs (by eye) | peak and final levels within about 0.01 m | yes, one open point |

### Gate 1: conservation and lake at rest (order 2)

| Test | Set-up | Result |
|---|---|---|
| Lake at rest | Bumpy bed, water level 0.5 m, 9.9% of cells dry, 600 s | max speed 3.9e-15 m/s; max water level change 1.1e-16 m |
| Closed basin | Dry at start, 50 mm/h rain for 30 min, 64 x 48 cells of 20 m | relative volume error 3.6e-16 |
| Open slope | Rain 80 mm/h, infiltration 10 mm/h, open east side | relative volume error 4.4e-16 |

`test_core.py` checks the same cases for order 1 and order 2.
A mutation check removes the bed from the solver. Then the lake moves and the test fails, as it must.
A test that cannot fail proves nothing.

![Lake at rest](figures/1_lake_at_rest.png)
![Rain on a closed basin](figures/2_rain_basin.png)

### Gate 2a: analytic dam breaks

SWASHES set-up: 10 m channel, dam at 5 m, upstream depth 0.005 m, t = 6 s. L1 error of h [m^2]:

| nx | Ritter, order 1 | Ritter, order 2 | Stoker, order 1 | Stoker, order 2 |
|---|---|---|---|---|
| 100 | 4.713e-04 | 2.535e-04 | 5.938e-04 | 2.625e-04 |
| 200 | 3.116e-04 | 1.307e-04 | 3.522e-04 | 1.318e-04 |
| 400 | 2.004e-04 | 6.627e-05 | 2.038e-04 | 6.765e-05 |
| 800 | 1.259e-04 | 3.639e-05 | 1.161e-04 | 3.172e-05 |
| 1600 | 7.813e-05 | 2.337e-05 | 6.661e-05 | 1.626e-05 |
| 3200 | 4.995e-05 | 1.731e-05 | 3.716e-05 | 7.919e-06 |

Observed order: Stoker order 2 is 0.96 to 1.09. Ritter order 2 falls from 0.96 to 0.41 on the finest grids.
A shock limits any scheme to order 1 in L1, so order 2 cannot do better on Stoker.
The Ritter drop comes from the dry front, where the depth goes to zero. That is a guess. A test would be to measure the error away from the front only.
Order 2 has the smaller error on every grid.

![Dam break profiles](figures/3_dambreak_profiles.png)
![Grid convergence](figures/4_dambreak_convergence.png)

### Gate 2b: friction

**A. Friction decay.** Flat bed, uniform flow, no gradients: du/dt = -g n^2 u^2 / h^(4/3).
The relative error is at round-off (1e-16 to 1e-15) for every time step from 1.9 s to 60 s.
This is not luck. For constant h, the semi-implicit update gives 1/u_new = 1/u + dt g n^2 / h^(4/3), and that is the exact solution.

**B. Uniform flow on a slope** (S = 0.001, n = 0.03, q = 1 m^2/s, exact h_n = 0.9689 m).

| dx [m] | order 1 error vs h_n | order 2 error vs h_n |
|---|---|---|
| 50 | 2.317e-02 | 6.6e-14 |
| 25 | 1.155e-02 | 1.0e-13 |
| 12.5 | 5.765e-03 | 1.8e-13 |
| 6.25 | 2.880e-03 | 2.9e-13 |

Order 1 converges at order 1.00. I derived its discrete steady state by hand: the slope force is g S (h - S dx/2), and the HLL mass flux has a diffusion term across the false bed step S dx.
The solver matches that prediction to every printed digit, so I understand where the order 1 error comes from.
Order 2 removes the false step, so it gives h_n exactly.

**C. Thin rain-fed film** (rain 50 mm/h on a 500 m plane, S = 0.005, n = 0.05).
This is the rain-on-grid case of the product. Reference: kinematic wave h(x) = (n R x / sqrt(S))^(3/5).
Relative L1 error of h over 0.2 L to 0.9 L:

| dx [m] | S dx / h | order 1 | order 2 | ANUGA (DE0) |
|---|---|---|---|---|
| 20 | 3.68 | 0.477 | 0.005 | 0.293 |
| 10 | 1.84 | 0.487 | 0.005 | 0.146 |
| 5 | 0.92 | 0.496 | 0.005 | 0.072 |
| 2.5 | 0.46 | 0.326 | 0.005 | 0.035 |
| 1.25 | 0.23 | 0.162 | 0.004 | not run |

Order 1 gives about half the correct depth until S dx / h < 1. Each face sees a false bed step S dx, which is larger than the film depth.
Order 2 has the same 0.5% error on every grid. A grid-independent error points to the reference: the kinematic wave neglects inertia. That is a guess. A full shallow water reference solution would confirm it.
The ANUGA numbers are confounded. My ANUGA set-up uses a transmissive outlet, and water piles up there (up to 100 mm, see the figure). Its mid-domain depth at 20 m is also low. Do not read this table as a ranking of the two solvers.

![Rain on a slope](figures/7_rain_slope.png)

### Gate 2c: cross-check with ANUGA

Rain-basin case (1280 m x 960 m, hills, dry start, 50 mm/h for 30 min, n = 0.05), both solvers on 20, 10 and 5 m.
Difference of depth at the 20 m comparison points, at t = 3600 s:

| dx [m] | RMS [m] | max [m] | CSI of wet area (h > 5 cm) |
|---|---|---|---|
| 20 | 0.0053 | 0.058 | 0.87 |
| 10 | 0.0041 | 0.022 | 0.91 |
| 5 | 0.0028 | 0.015 | 0.94 |

The difference falls with refinement, so the two solvers converge to the same answer.
With the first-order solver, the RMS difference at 20 m was 0.0315 m. That result led to gate 2b C.
At t = 600 s ANUGA shows exactly the rain depth (8.33 mm) everywhere, on every grid, so in ANUGA the film has not moved yet. I did not find the cause.

![ANUGA cross-check](figures/6_anuga_check.png)

### Gate 2d: Environment Agency benchmark (Neelz and Pender 2010)

Input data: the official EA data set (Open Government Licence v3.0), checked by SHA-256.
The report gives results only as graphs. I read the full-model curves by eye (about +-0.01 m, +-3 min).
These reference values are approximations, not data.

**Test 4, flood spreading over a flat floodplain** (1000 m x 2000 m, 20 m^3/s inflow, n = 0.05, 5 h).
The specified grid is 5 m. I ran 20 m and 10 m, because 5 m is too slow for the NumPy solver.

| Point | Peak depth, report (by eye) | 20 m | 10 m | Arrival, report (by eye) | Arrival (h > 1 cm), 10 m |
|---|---|---|---|---|---|
| 1 | 0.32 | 0.322 | 0.317 | ~8 min | 10.5 min |
| 2 | 0.28 | 0.268 | 0.272 | ~15 min | 16.6 min |
| 3 | 0.23 | 0.225 | 0.227 | ~27 min | 30.5 min |
| 4 | 0.20 | 0.198 | 0.200 | ~43 min | 45.4 min |
| 5 | 0.18 | 0.179 | 0.180 | ~58 min | 61.2 min |
| 6 | 0.175 | 0.174 | 0.175 | ~62 min | 65.9 min |

All peak depths are within 0.012 m of the report curves. The relative mass error is below 1e-14.
The arrival times are 2 to 4 min later than my reading of the graphs. My arrival criterion is h > 1 cm. The graphs show the first rise above zero, which comes earlier. The report says that the full models differ by up to about 5 min in arrival time.
Peak speeds (10 m: 0.37, 0.24, 0.16, 0.12 m/s at points 1-4) look consistent with the report graphs, but I did not tabulate those graphs.

![EA Test 4](figures/8_ea_test4.png)

**Test 2, filling of floodplain depressions** (2000 m x 2000 m, 16 depressions, 20 m grid, 48 h).

The inflow volume is 97,200.0 m^3, as the hydrograph gives. The final volume is the same. Relative mass error: 1.5e-16.
Water levels [m]. "Report" values are my reading of the full-model curves (about +-0.01 m).
The report graphs for points 3, 4, 7, 8 end at 24 h, so I compare those at 24 h.

| Point | Peak, report | Peak, swe2d | Final, report | Final, swe2d |
|---|---|---|---|---|
| 1 | - | 8.589 | ~8.59 (48 h) | 8.588 (48 h) |
| 2 | ~8.92 | 8.919 | ~8.875 (48 h) | 8.873 (48 h) |
| 3 | ~9.345 | 9.342 | ~9.215 (24 h) | 9.210 (24 h) |
| 4 | ~9.75 | 9.749 | ~9.545 (24 h) | 9.539 (24 h) |
| 5 | - | - | 8.09 to 8.27, still rising (46 h) | 8.229, still rising (48 h) |
| 6 | ~8.64 | 8.639 | ~8.63 (48 h) | 8.623 (48 h) |
| 7 | ~9.02 | 9.018 | ~8.97 (24 h) | 8.960 (24 h) |
| 8 | ~9.38 | 9.378 | ~9.30 (24 h) | 9.289 (24 h) |

The peaks agree within 0.005 m. The levels at 24 h are 0.005 to 0.011 m lower than my reading. That is about the spread between the full models.
The pattern of wet depressions matches the report map: columns 1 and 2 wet, in column 3 only points 10 to 12, column 4 dry.
Open point: at point 5 the water arrives after 5.3 h. In the report most full models rise at about 10 to 13 h, two at about 6 to 7 h.
So my first arrival at point 5 is earlier than every full model. The figure shows that this first arrival is a trickle of about 4 cm; the main rise starts at about 8 h. A guess: the 20 m block mean of the 2 m DEM lowers the sill that feeds point 5. A test: run with the sill height from the 2 m DEM, or on a 10 m grid.

![EA Test 2](figures/9_ea_test2.png)

Tests 5 and 6 are not run yet. Test 5 needs about 2 x 10^10 cell updates on a rectangular grid, too slow for NumPy.
Test 8A (urban rainfall) is not in the public data set.

### Speed

Cell updates per second on a 250 x 250 grid, one core of this cloud machine, measured alone:
order 1: 3.9e6; order 2: 1.48e6 (`results/verification.json`).
Order 2 does two stages per step and uses CFL 0.25 instead of 0.45. So it is about 4.7 times slower for the same simulated time.
Estimate for the blueprint case (5 x 5 km, 20 m cells, 6 h): about 32,000 steps x 62,500 cells = 2.0e9 updates, so about 22 minutes.
This is an estimate, not a measurement of that case.
If planners need an answer in a few minutes, accelerate the solver first (Numba, then threads). An FNO is not necessary for that.

## Errors that I found in my own output

The verification chain caught each of these. Each one gave a plausible result before the test.

1. **Wrong analytic reference.** The first Stoker formula missed a square. The grid study showed it: the error did not fall. The analytic profile also lost 4% of the water. Lesson: check the reference against a conservation law before you judge a model with it.
2. **False backwater at the open outlet.** The ghost cell copied the bed, so the last face had no bed step. Water piled up near the outlet. Fix: continue the bed slope into the ghost cell.
3. **Steady state that depends on dt, twice.** First, the friction speed came from the provisional discharge after the flux step. Second, in order 2, friction came once after both Heun stages, so stage 2 moved water that friction had not slowed. Both gave a steady depth that changed with the time step. Fix: speed from the start of the stage, friction inside each stage. The second fix also reduced the rain-film error at 20 m from 0.351 to 0.005.
4. **Wall leak in order 2.** The ghost cell had zero slope, so the two face states at a wall were not mirror images. 184 m^3 entered a closed basin. Fix: mirrored ghost slopes.
5. **Negative depths in order 2 at CFL 0.25.** The CFL estimate uses |u| + c, but a front into a dry cell moves at u + 2c. Fix: repeat such a step with dt/2.
6. **A wrong guess of mine.** I first blamed the open boundary for the 0.5% order 2 error in the uniform flow test. The fix there did not change the number. A term-by-term balance then showed the real cause (item 3).

## Limits and parts not verified

- Rain-on-grid at 20 m: the order 2 result on a uniform slope is good, but real terrain has curvature and micro-topography that a 20 m grid cannot see.
- No real catchment and no historical event yet (blueprint step 3).
- EA reference values are read by eye from graphs. Tests 5, 6, 8A are not run.
- One seed and one machine for the speed numbers.
- No sewer, no buildings, no 3D effects near breaches. See the blueprint.

## Files

| File | Content |
|---|---|
| `swe2d.py` | Solver core |
| `analytic.py` | Ritter and Stoker solutions |
| `cases.py` | Gate 1 cases and the synthetic beds |
| `test_core.py` | Automatic tests (pytest), both orders |
| `verify.py` | Gate 1 numbers, gate 2a dam breaks, speed |
| `verify_friction.py` | Gate 2b friction tests |
| `verify_rain_slope.py` | Gate 2b thin rain-fed film |
| `anuga_check.py` | Gate 2c cross-check with ANUGA |
| `ea_tests.py` | Gate 2d EA Tests 2 and 4 (downloads the data to `data/`, not committed) |
| `run_all.sh` | Runs everything, about 1 hour |
