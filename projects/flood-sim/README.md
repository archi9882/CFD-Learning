# Flood simulator, version 1: solver core, verification chain, first real event

This project builds a flood inundation simulator for urban planners.
Planners ask "what happens if this rain falls?" and compare two scenarios.
The plan is in the blueprint (claude.ai artifact "洪水模擬器架構藍圖").

This folder holds steps 1 to 3 of the plan: the solver core, its verification chain, and a
first real event (Typhoon Gaemi, Kaohsiung Sanmin, July 2024). There is no FNO, API or Docker yet.
The solver has a NumPy backend (the reference) and a Numba backend (about 8 times faster on 4 cores).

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
| Backend | NumPy (reference) or Numba (`swe2d_numba.py`, same numerics, parallel loops) | Numba is the default when it is installed and n is uniform. A test shows that both give the same result to 1e-12. |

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
| 2d | EA Test 2, depressions | Report graphs (by eye) | peak and final levels within about 0.01 m | yes; point 5 arrival depends on the grid |
| 2e | EA Test 5, dam break along a real valley | Report graphs (by eye) | all 7 peak levels inside the full-model range | yes |
| 2e | EA Test 6A, dam break with a building (lab) | UCL measurements (by eye) | same range as the full models | yes |
| 2e | EA Test 6B, the same at field scale | Report graphs (by eye) | G6 level within 0.02 m from 60 s to 600 s | yes |
| 2e | Froude similarity, 6A x 20 | Exact: h/20 at t/sqrt(20) | 8.7e-15 m, after H_DRY is also scaled | yes |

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
The specified grid is 5 m. I ran 20 m, 10 m and 5 m (5 m: 702 s with Numba, 3 threads, while another run used the fourth core).

| Point | Peak depth, report (by eye) | 20 m | 10 m | 5 m | Arrival, report (by eye) | Arrival (h > 1 cm), 5 m |
|---|---|---|---|---|---|---|
| 1 | 0.32 | 0.322 | 0.317 | 0.322 | ~8 min | 10.4 min |
| 2 | 0.28 | 0.268 | 0.272 | 0.274 | ~15 min | 16.8 min |
| 3 | 0.23 | 0.225 | 0.227 | 0.228 | ~27 min | 30.5 min |
| 4 | 0.20 | 0.198 | 0.200 | 0.200 | ~43 min | 45.6 min |
| 5 | 0.18 | 0.179 | 0.180 | 0.181 | ~58 min | 61.7 min |
| 6 | 0.175 | 0.174 | 0.175 | 0.176 | ~62 min | 66.1 min |

At the specified 5 m grid all peak depths are within 0.006 m of the report curves. The relative mass error is below 1e-14 on every grid.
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
Point 5 (investigated): on the 20 m grid the water arrives (h > 1 cm) after 5.3 h. In the report most full models rise at about 10 to 13 h; TUFLOW FV and InfoWorks 2D at about 6 to 7 h.
What the runs show (`results/ea_tests.json`, key `test2_point5_study`, and snapshots from a separate run):
- From 4 h to 6 h a film of about 1 mm flows over the two sills into the point 5 depression (about 0.001 m^3/s). The levels in the neighbour depressions are still below the sill crests (8.586 m and 8.63 m). By 7 h about 95 m^3 has arrived. That is enough for 1 cm at the lowest cell. The main inflow starts at about 8 h, when the point 6 depression reaches its sill.
- With h > 5 cm as the criterion, the arrival is 9.0 h.
- Guess 1, "the 20 m block mean lowers a sill": wrong. A point-sampled bed gives 5.34 h.
- Guess 2, "the dry threshold lets the film move": wrong. H_DRY = 1 mm gives 5.34 h (1e-6 m gives 5.26 h).
- Grid: 10 m gives 6.51 h and a 48 h level of 8.201 m (20 m: 8.229 m; report: 8.09 to 8.27 m). So the arrival depends on the grid. It moves toward the report values when the grid is finer.

The report gives the same reason for the spread between the full models: "the flow of water between the depressions is very shallow".
Remaining guess: on a coarse grid the film on the sills is spread by numerical diffusion. Cells next to dry cells use order 1, and gate 2b shows that order 1 is poor for thin films when S dx / h > 1. A test: a 5 m run (about 1.5 h with Numba), or a run with order 2 also next to dry cells.

![EA Test 2](figures/9_ea_test2.png)

### Gate 2e: Environment Agency dam-break tests 5 and 6 (Numba backend)

Script: `ea_dambreak.py`. Same data set and the same "read by eye" limit as gate 2d.

**Test 5, dam break along a real valley** (smoothed 10 m DEM, 50 m grid, n = 0.04, peak inflow 3000 m^3/s, 30 h).
The cells outside the active-area polygon (from the shapefile) get a high bed and act as walls.
Result: 7643 active cells (19.11 km^2; the report says about 7600 cells and 19.02 km^2).
Run: 120,781 steps, 1371 s wall time (Numba, 4 threads, while other runs shared the CPU). Relative mass error 3.0e-15.

| Point | Bed, swe2d (report) | Peak level, swe2d | Peak level, report range | Arrival (h > 10 cm) [h] | Arrival, report range [h] | Final level, swe2d (report) |
|---|---|---|---|---|---|---|
| 1 | 171.32 (~171.3) | 174.85 | 174.6 to 175.1 | 0.45 | 0.35 to 0.45 | 172.26 (~172.3) |
| 2 | 162.65 (~162.7) | 166.19 | 165.9 to 166.4 | 0.72 | 0.65 to 0.75 | 162.65 (~162.7) |
| 3 | 150.68 (~150.7) | 155.97 | 155.8 to 156.2 | 0.94 | 0.8 to 0.9 | 152.56 (~152.65) |
| 4 | 146.53 (~146.6) | 152.33 | 152.1 to 152.9 | 1.51 | 1.35 to 1.55 | 150.27 (~150.3) |
| 5 | 144.49 (~144.5) | 148.67 | 148.5 to 149.0 | 3.32 | 2.9 to 3.3 | 148.67 (~148.6) |
| 6 | 172.28 (~172.15) | 173.74 | 173.6 to 174.0 | 0.52 | 0.45 to 0.55 | 172.28 (~172.3) |
| 7 | 152.84 (~152.75) | 155.74 | 155.6 to 155.95 | 1.01 | 0.95 to 1.05 | 152.84 (~152.9) |

All 7 peak levels are inside the full-model range. The arrival times are inside the range or at most 0.04 h after it.
The bed levels agree with the pre-flood levels in the report graphs within 0.13 m. This checks the DEM reading and the point positions.
Peak speeds at points 4, 6, 7: 1.84, 2.66, 1.41 m/s. The report gives the full-model ranges 1.6 to 2.2, 1.9 to 3.1 and 1.1 to 1.6 m/s.

![EA Test 5](figures/10_ea_test5.png)

**Test 6A, dam break with one building, laboratory scale** (0.1 m grid, n = 0.01, 56,560 cells, 120 s).
The reference is the UCL measurement (Soares-Frazao and Zech 2002), read by eye. For G6 the figure shows only the model curves, so I read those.
Run: 13,365 steps, 110 s wall time, relative mass error 2.4e-16. Depth [m], swe2d (reference):

| Point | Values |
|---|---|
| G1 | t=8 s: 0.103 (0.11); t=30 s: 0.062 (0.05) |
| G2 | t=10 s: 0.026 (0.035); t=20 s: 0.111 (0.10); t=30 s: 0.088 (0.09) |
| G3 | t=4 s: 0.111 (0.12); t=25 s: 0.083 (0.06) |
| G4 | t=3 s: 0.090 (0.12); t=15 s: 0.087 (0.09); t=28 s: 0.058 (0.075) |
| G5 | t=5 s: 0.087 (0.10); t=25 s: 0.057 (0.06) |
| G6 | t=5 s: 0.357 (0.35); t=15 s: 0.271 (0.27); t=20 s: 0.219 (0.21); t=30 s: 0.172 (0.163); t=60 s: 0.098 (0.088) |

The differences are similar to those of the full models in the report. The measurements also oscillate by about 0.01 m.
The main feature is the hydraulic jump that moves back upstream past G2. In swe2d it passes G2 at about 11 s. The measured rise is at about 13 to 17 s. In the report the full models put it between about 5 s and "too late".
At G2 the peak speed is 2.21 m/s. The measured plateau is about 2.2 m/s.
The value at G4, t = 3 s is low because the first peak is sharp: the swe2d peak is 0.108 m and comes a little later.

**Test 6B, the same at field scale** (2 m grid, n = 0.05, 1800 s). Reference: the full-model curves.
Run: 29,891 steps, 268 s wall time, relative mass error 2.2e-16.

| Point | Depth [m], swe2d (report) |
|---|---|
| G3 | t=100 s: 2.047 (2.2); t=600 s: 1.276 (1.3) |
| G4 | t=100 s: 2.045 (2.15); t=600 s: 1.276 (1.3) |
| G5 | t=100 s: 1.888 (2.0); t=600 s: 1.275 (1.3) |
| G6 | t=60 s: 5.507 (5.5); t=100 s: 4.285 (4.3); t=200 s: 2.615 (2.6); t=300 s: 1.851 (1.85); t=600 s: 1.299 (1.3) |

Upstream of the gap (G6) swe2d follows the report curves within 0.02 m. Downstream (G3 to G5) the depths at 100 s are at the low edge of the full-model band (about 1.9 to 2.6 m). ANUGA, ISIS and SOBEK are also at that edge.
Note on the data: the 6B DEM has the same bed values as 6A. Only the cell size is 20 times larger. So the side slopes and the building edge cells are not scaled.

![EA Test 6](figures/11_ea_test6.png)

**Froude similarity check** (my own test, not an EA test). Multiply the 6A bed, depths and dx by 20, n by 20^(1/6), and time by sqrt(20).
Every term of the discrete equations then scales in the same way, so h/20 must equal the 6A depth.
First result after 5 s: a difference of 7.8e-4 m. So some constant in the code had hidden units.
The cause is `H_DRY` = 1e-6 m, the depth below which the velocity is set to zero. It is a fixed length. With `H_DRY` also multiplied by 20 the difference is 8.7e-15 m, with the same 947 steps.
So H_DRY is the only scale-dependent constant. Its effect is local, at wet/dry fronts. `test_core.py` now checks the similarity on a small case, both orders. The test fails if H_DRY is not scaled.

Test 8A (urban rainfall) is not in the public data set.

### Speed

Cell updates per second on a 250 x 250 grid, this cloud machine (4 cores), measured alone (`results/verification.json`):

| Backend | Order 1 | Order 2 |
|---|---|---|
| NumPy, 1 core | 3.2e6 | 1.22e6 |
| Numba, 4 threads | 1.39e7 | 7.29e6 |

The numbers vary between runs. Two more order 2 runs with Numba gave 6.8e6 and 9.3e6. An earlier NumPy run gave 1.48e6.
So Numba is about 6 to 7.5 times faster than NumPy for order 2. The Numba kernel alone was faster (1.13e7), but the Python loop around it (time step, inflow, records) also takes time.
Estimate for the blueprint case (5 x 5 km, 20 m cells, 6 h, order 2): about 32,000 steps x 62,500 cells = 2.0e9 updates, so about 4 to 5 minutes with Numba (NumPy: about 27 minutes).
This is an estimate, not a measurement of that case.
For planners who compare scenarios, a few minutes is acceptable. An FNO is not necessary for that.

## Step 3: a real catchment and a real event

Site and event: Kaohsiung Sanmin and the Love River basin, Typhoon Gaemi (2024-07-24 to 07-26).
The definition of each term in the step 3 tables and figures is in `GLOSSARY.md`.
The reasons and the all-Taiwan comparison are in `SITE_SELECTION.md`.
The data sources are in `events/kaemi/DATA_SOURCES.md`.

### Model set-up

| Item | Choice | Status |
|---|---|---|
| Bed | MOI 20 m LiDAR DTM, 250 x 250 cells, TWD97 TM2, TWVD2001. LiDAR date 2024-06-28 (4 weeks before Gaemi). | data |
| Love River channel | LiDAR sees the water surface (about 0.1 m), not the river bed. Bridge decks (1.7-5.7 m) cut the channel into closed ponds. `event.py` opens them by a least-cost path, and opens 45-degree channels at corner contacts: 114 cells. | guess; checked against OSM (see "Bridge cell check") |
| Sea level at the mouth | Constant 0.6 m or 1.36 m in the tidal cells (49 cells at the south and west edges). The tide series is missing. NCDR gives a 136 cm peak at the Kaohsiung tide station with no datum. | assumption |
| Other box edges | "outflow" (water leaves, none enters) | assumption |
| Rain | 14 CWA gauges, official 10 min values (Civil IoT history), inverse distance squared. Box mean 440.50 mm in the 20 h from 2024-07-24 12:00 UTC. The hourly third-party copy gives the same total. | official data |
| Sewers and pumps | Not modelled as pipes. Sensitivity: a uniform sink of 0 or 20 mm/h (fit), or 45.7 and 64.5 mm/h (design rule, see "Sewer design capacity"). | assumption |
| Buildings | Not in the bed. One Manning n = 0.03 for all surfaces. | assumption |
| Validation | 16 Civil IoT flood sensors in the box (depth above the road, about 10 min), official history files. The third-party snapshots have the same peaks. | official data |

Two model values are compared with each sensor:

- **centre cell**: the depth in the 20 m cell that holds the sensor.
- **street level**: the highest water level of the wet cells in the 3 x 3 block, minus the median bed of the block.
  A sensor stands on a road. A 20 m cell can be a drain or a canal, with a bed metres below the road.
  I added this value after the first comparison showed such a cell (FL0002, see below).
  So it is a choice made after I saw the data. Both values are in the table.

### Results

**These Gaemi runs are calibration, not validation.** The 20 mm/h sink was chosen from the same
sensor data. The formal calibration on two events and the validation on six other events are in
"Step 3b" and "Step 3c" below.

Main runs: official 10 min rain, 20 h from 2024-07-24 12:00 UTC. The tag gives the sea level [m]
and the sewer sink [mm/h]; `_r10` = 10 min rain. The sink acts only outside the river channel
(fix of 2026-12-29). All runs with a sink, the hourly cross-check runs included, were run
again after this fix.

Model value **street level**:

| run | peak bias [m] | peak MAE [m] | peak RMSE [m] | H/M/F | CSI | arrival bias [h] | peak time bias [h] | mass error [m^3] | wall [min] |
|---|---|---|---|---|---|---|---|---|---|
| gaemi_tide0.6_sewer0_r10 | 0.22 | 0.30 | 0.34 | 14/0/2 | 0.88 | -6.8 | 0.2 | -9.1e-08 | 32 |
| gaemi_tide0.6_sewer20_r10 | -0.15 | 0.25 | 0.39 | 13/1/2 | 0.81 | -0.3 | 0.9 | -1.6e-08 | 22 |
| gaemi_tide1.36_sewer20_r10 | -0.10 | 0.25 | 0.37 | 13/1/2 | 0.81 | -0.3 | 1.2 | -1.3e-07 | 25 |

Model value **centre cell**:

| run | peak bias [m] | peak MAE [m] | peak RMSE [m] | H/M/F | CSI | arrival bias [h] | peak time bias [h] | mass error [m^3] | wall [min] |
|---|---|---|---|---|---|---|---|---|---|
| gaemi_tide0.6_sewer0_r10 | 0.45 | 0.45 | 0.70 | 14/0/1 | 0.93 | -7.4 | 0.2 | -9.1e-08 | 32 |
| gaemi_tide0.6_sewer20_r10 | 0.07 | 0.23 | 0.38 | 13/1/1 | 0.87 | -0.5 | 0.8 | -1.6e-08 | 22 |
| gaemi_tide1.36_sewer20_r10 | 0.14 | 0.24 | 0.43 | 14/0/1 | 0.93 | -1.2 | 1.1 | -1.3e-07 | 25 |

Cross-check runs with the hourly rain (third-party CODIS copy; `gaemi_v1_30h_nodiag` is the
first run: 30 h, before the 45-degree channel fix). Same sensors (official file).

Street level:

| run | peak bias [m] | peak MAE [m] | peak RMSE [m] | H/M/F | CSI | arrival bias [h] | peak time bias [h] | mass error [m^3] | wall [min] |
|---|---|---|---|---|---|---|---|---|---|
| gaemi_v1_30h_nodiag | 0.27 | 0.31 | 0.35 | 14/0/2 | 0.88 | -6.4 | 0.3 | -3.5e-07 | 65 |
| gaemi_tide0.6_sewer0 | 0.21 | 0.30 | 0.35 | 14/0/2 | 0.88 | -6.4 | 0.3 | -1.7e-08 | 40 |
| gaemi_tide0.6_sewer20 | -0.18 | 0.25 | 0.39 | 13/1/2 | 0.81 | 0.3 | 1.1 | 2.2e-07 | 24 |
| gaemi_tide1.36_sewer20 | -0.12 | 0.25 | 0.38 | 13/1/2 | 0.81 | 0.3 | 1.3 | 7.1e-08 | 28 |

Centre cell:

| run | peak bias [m] | peak MAE [m] | peak RMSE [m] | H/M/F | CSI | arrival bias [h] | peak time bias [h] | mass error [m^3] | wall [min] |
|---|---|---|---|---|---|---|---|---|---|
| gaemi_v1_30h_nodiag | 0.50 | 0.50 | 0.89 | 14/0/1 | 0.93 | -7.8 | 0.3 | -3.5e-07 | 65 |
| gaemi_tide0.6_sewer0 | 0.44 | 0.44 | 0.68 | 14/0/1 | 0.93 | -7.5 | 0.3 | -1.7e-08 | 40 |
| gaemi_tide0.6_sewer20 | 0.03 | 0.22 | 0.34 | 13/1/1 | 0.87 | 0.2 | 1.0 | 2.2e-07 | 24 |
| gaemi_tide1.36_sewer20 | 0.11 | 0.23 | 0.41 | 14/0/1 | 0.93 | -0.6 | 1.2 | 7.1e-08 | 28 |

Wall time: Numba, 4 cores, 250 x 250 cells; other runs shared the CPU part of the time.
Flooded area (peak depth > 0.10 m, 10 min rain): 13.3 km^2 without sink, 10.3 km^2 with the
20 mm/h sink (of 25 km^2). Figures: `figures/14_event_<tag>.png`.

Threshold for "flooded": 0.10 m. H/M/F = hits, misses, false alarms over the 16 sensors.
Arrival bias = model minus sensor time of the first 0.10 m (negative = model too early).
One run per setting. Each run is deterministic, so there is no seed spread. The spread that
matters here comes from the assumptions in the table above, not from random numbers.

### Sewer design capacity (independent of the sensors)

Source: NLMA, 《雨水下水道設計指南》 (2020-09), table 3-4, Kaohsiung weather station, Horner
fits of the Water Resources Agency: i = A / (t + B)^c [mm/h, t in min]. `python event.py design`:

| T [yr] | A | B | c | i(10) | i(30) | i(60) | i(120) | C i(60) [mm/h] |
|---|---|---|---|---|---|---|---|---|
| 2 | 781.267 | 12.938 | 0.607 | 116.7 | 79.7 | 57.8 | 40.2 | 45.7 |
| 3 | 869.887 | 15.274 | 0.639 | 110.4 | 76.1 | 55.0 | 37.8 | 43.4 |
| 5 | 1445.556 | 32.397 | 0.635 | 133.9 | 104.7 | 81.6 | 59.4 | 64.5 |

(The 3 yr fit uses ROC years 49-89; the 2 and 5 yr fits use 37-39 and 49-104. The guide prints
the 2 and 5 yr rows up to 0.9 mm/h different from the formula; a test checks both.)

The design rule is the rational method, Q = C i A / 360. So the pipes carry a flow per unit area
of C i(t_c, T). That is the sink rate. My choices (not from the Kaohsiung plans): T = 5 yr (the
old rule for provincial cities; the guide now recommends 2-10 yr), C = 0.79 (median for
residential areas, guide table 3-8), t_c = 60 min (assumed trunk concentration time). A shorter
t_c gives a larger rate, so 60 min is the low end for a trunk.

Same set-up as the main runs (sea level 0.6 m, 10 min rain), street level:

| run | peak bias [m] | peak MAE [m] | peak RMSE [m] | H/M/F | CSI | arrival bias [h] | peak time bias [h] | mass error [m^3] | wall [min] |
|---|---|---|---|---|---|---|---|---|---|
| gaemi_tide0.6_sewer20_r10 (fit) | -0.15 | 0.25 | 0.39 | 13/1/2 | 0.81 | -0.3 | 0.9 | -1.6e-08 | 22 |
| gaemi_tide0.6_sewer45.7_r10 (2 yr) | -0.42 | 0.42 | 0.53 | 10/4/0 | 0.71 | 1.8 | -0.4 | -1.9e-07 | 14 |
| gaemi_tide0.6_sewer64.5_r10 (5 yr) | -0.55 | 0.55 | 0.66 | 1/13/0 | 0.07 | 0.8 | -2.1 | -9.2e-09 | 10 |

Centre cell: 45.7 mm/h gives bias -0.34 m, H/M/F 12/2/0, CSI 0.86, arrival +1.9 h;
64.5 mm/h gives -0.53 m, 3/11/0, CSI 0.21. Flooded area (> 0.10 m): 10.3 km^2 (20 mm/h),
5.4 km^2 (45.7), 1.3 km^2 (64.5). The box-mean rain peaked at 84.3 mm/h (10 min) and
69.5 mm/h (1 h mean).

Result: **a sewer that works at its design capacity almost removes the flood.** With the 5 yr
capacity only 1 of 14 flooded sensors floods in the model. The sensors show that the real
system removed far less during Gaemi; the 20 mm/h fit is about one third of the 5 yr value.
Guesses for the gap, each with a test:

- Backwater: the outfalls drain to the Love River, and a high river or sea level blocks them.
  Test: the river stage at the outfalls (Kaohsiung WRB data), or a sink that falls to zero when
  the river level is above the outfall invert.
- The design flow is for each pipe at its own t_c, not for the whole area at once. A uniform sink
  also acts where no pipe exists. Test: a 1D pipe network (SWMM) on the trunk lines.
- Inlets, blocked grates and pumping-station limits. Test: the pumping-station records.
- Not all planned pipes exist. The guide gives 669.83 km built in Kaohsiung up to 2019 but no
  rate for the box.

A model error that this test showed, now fixed: the sink removed water from every wet cell,
also from the river channel. With 64.5 mm/h the sink removed 1.134e7 m^3 against 1.101e7 m^3 of
rain, and the tidal cells added 2.6e5 m^3. So the sink drained the river, and the sea refilled
it. Fix (2026-12-29): the sink acts only outside the channel and carved cells (60982 of 62500
cells). After the fix, at 64.5 mm/h: sink 1.074e7 m^3 (less than the rain), tidal cells
8.4e3 m^3. The sensor metrics changed by 0.00 to 0.02 m in peak bias at 20 and 45.7 mm/h.
At 64.5 mm/h the centre cell hits went from 2 to 3. The conclusion above does not change.

### Bridge cell check

`bridges.py` compares the 114 carved cells with the OSM bridges and waterways (254 ways; data
and licence in `events/kaemi/DATA_SOURCES.md`). A line within 30 m (1.5 cells) of a cell
centre counts. Figure: `figures/15_bridge_check.png`. Table: `results/bridge_check.json`.

| class | cells | meaning |
|---|---|---|
| bridge | 48 | the carve removes a bridge deck: expected |
| waterway | 49 | an open channel narrower than a cell (幸福川, 寶珠溝, upper Love River): the DTM cell shows the bank. The path is right; the cross-section is not |
| culvert | 3 | only a culvert near: water passes, but in a pipe |
| weir/dam | 2 | next to an unnamed OSM dam line: a real obstruction |
| none | 12 | no OSM line within 30 m. 4 groups (bed up to 2.75 m) join a 45-cell and a 10-cell low area (about lon 120.285, lat 22.647, east of the river) to the river. What these low areas are is not checked |

Of the 86 OSM bridges that touch the channel, 59 cross cells that are already low in the DTM
(the LiDAR ground filter removed the deck; for example 中正橋, 七賢橋, 建國橋 and 高雄橋),
and 27 cross carved cells.

Test of the 14 suspect cells (none + weir/dam): the run `gaemi_tide0.6_sewer20_r10_osmcarve`
keeps them at the DTM level. One change against `gaemi_tide0.6_sewer20_r10`.

Result: 100 carved cells instead of 114. Street level and centre cell metrics are the same to
0.01 m (street level: bias -0.16 m against -0.15 m, CSI 0.81, arrival -0.3 h). Only FL0002
changes: centre cell 2.767 m to 2.808 m. Flooded area 10.327 to 10.337 km^2 (runs after the
sink fix). So the suspect cells do not
change the sensor comparison. I keep the 114-cell bed for the main runs, so that the earlier
numbers stay comparable; the 12 cells stay an open question.

### What the comparison shows

1. **The missing sewers leave three marks.** Without a sink the model floods 6.8 to 7.4 h too
   early, peaks 0.22 to 0.45 m too deep (mean bias), and keeps the water after the rain stops.
   The sensors stay dry until the rain exceeds about 20 mm/h (07-24 21:00 UTC onward) and drain
   within about 2 h after the peak. Before the hourly-rain sink run I predicted that a 20 mm/h
   sink would move the arrival close to the sensors. Result: arrival bias +0.3 h (hourly rain),
   -0.3 to -0.5 h (10 min rain). The prediction held.
2. **Rain resolution matters for a threshold.** The 10 min rain has short bursts above 20 mm/h
   that the hourly mean hides. A sink acts like a threshold on the intensity, so the bursts start
   the flooding earlier: the arrival bias moves from +0.3 h to -0.3 h. The totals are the same.
3. **The sink fixes the onset, not the recession.** With 20 mm/h the model still drains much
   slower than the sensors. A uniform sink cannot remove water fast from one street: inlets and
   pumping stations do that locally. Guess: a real pipe network with outfalls to the river is
   needed for the recession. Test: a 1D sewer model, or the pumping-station records.
4. **20 mm/h is not a measured value.** I chose it from the rain rate at which the sensors start
   to read water. So the good arrival time partly comes from a fit to the same data. The
   independent design value (45.7 to 64.5 mm/h) is 2.3 to 3.2 times larger and removes most of
   the flood (see "Sewer design capacity"). So the fit says that the real system worked far
   below its design capacity during Gaemi. Why is open; the guesses are in that section.
5. **Representativeness.** FL0002 stands on a street next to a 45-degree canal. The centre cell
   is the canal: 2.77 m (10 min rain, sink) against 1.44 m measured; street level gives much
   less. Neither value is right. The 20 m grid cannot resolve a street beside a canal.
6. **What the model gets right.** With the sink, 13 of 14 flooded sensors are flooded in the
   model, the mean peak time is 0.8 to 0.9 h late, and the peak depth error is within 0.2 m at
   RV1050, RV1058, RV1053 and FL0003 (centre cell).
7. **Sea level matters only near the river.** Sea level 1.36 m instead of 0.6 m raises the peak
   by 0.09 to 0.12 m at 7 sensors near the river (RV1058, RV1052, RV1049, RV1053, RV1047, FL0075,
   FL0039), by 0.22 m in the canal cell of FL0002, and by 0.00 to 0.08 m at the other 8 (centre
   cell, 10 min rain; runs after the sink fix). The flooded area grows from 10.3
   to 10.6 km^2. So the missing tide series limits the riverside results most.
   The CWA tide statistics (`events/kaemi/DATA_SOURCES.md`) give 1.340 m TWVD2001 as the
   July 2024 maximum and 0.466 m as the July mean tide level. So 1.36 m is close to the peak,
   and 0.6 m lies between the mean tide level and the mean high water (0.884 m).

### Step 3 limits

- No tide series and no Love River stage. The sea level is a constant assumption.
- No sewer network and no pumps. The sink is a uniform rate; it does not fill up or surcharge.
  It acts only outside the river channel, so it has no outfall: the water leaves the model.
- The design sink uses my choices of T, C and t_c, not the Kaohsiung sewer plans.
- The rain and sensor data are official files from the Civil IoT history service. Its TLS
  certificate had expired; the download accepted only the one pinned certificate (Archi's decision).
- The carved cells are checked against OSM (2026 data), not against a survey. 12 cells have no
  OSM bridge or waterway near them.
- The river channel has no depth below the LiDAR water surface.
- Calibrated on two events, validated on six; the validation fails (step 3c). One grid (20 m).
  No grid study on the real catchment yet.
- Two sensors (FL0002 1.44 m, FL0003 1.36 m) read much more than their neighbours. They can be
  real or saturated. Not checked.

## Step 3b: calibration of the sewer sink (two events)

The plan, the objective and the pass criteria were committed before these runs
(`CALVAL_PLAN.md`). The event data are in `events/` (see `events/EVENTS.md`).

- Free parameter: the sewer sink q_s. Everything else is fixed (n = 0.03, sea level 0.6 m,
  10 min rain, street-level model value).
- Events: Gaemi (2024-07) and 2025-07-06. Both 20 h windows from the same rule.
- Objective: mean absolute error of the sensor peak depth over both events together
  (16 + 11 reporting sensors).
- Grid: 10, 15, 20, 25, 30, 40 mm/h. Command: `python calval.py calibrate`.

| q_s [mm/h] | pooled peak MAE [m] | kaemi MAE [m] | kaemi CSI | ev20250706 MAE [m] | ev20250706 CSI |
|---|---|---|---|---|---|
| 10 | 0.229 | 0.246 | 0.88 | 0.204 | 0.45 |
| 15 | 0.210 | 0.229 | 0.88 | 0.181 | 0.45 |
| 20 | 0.219 | 0.252 | 0.81 | 0.172 | 0.36 |
| 25 | 0.227 | 0.267 | 0.81 | 0.170 | 0.18 |
| 30 | 0.239 | 0.300 | 0.75 | 0.150 | 0.20 |
| 40 | 0.272 | 0.372 | 0.69 | 0.127 | 0.00 |

Result: **q_s = 15 mm/h** (lowest pooled MAE). This value is fixed for the validation.

What the calibration shows:

1. **The constant sink fails the stationarity check.** Gaemi alone gives 15 mm/h. 2025-07-06
   alone gives 40 mm/h, the edge of the grid. The difference (25 mm/h) is more than the 10 mm/h
   limit of the plan. So one constant sink does not describe both events. The plan says to report
   this and to validate with the joint value. I did that.
2. **The MAE of the small event rewards a model that floods nothing.** On 2025-07-06 the
   observed peaks are at most 0.31 m. At 40 mm/h the model floods no sensor (CSI 0.00), but the
   MAE is the lowest, because every error is then at most the observed depth. So the peak MAE
   alone is a weak objective for small events. I chose the objective before the runs; I report
   this weakness and do not change the objective now.
3. **The objective is flat.** The pooled MAE changes by only 0.019 m from 10 to 20 mm/h.
   So the data constrain q_s only weakly between 10 and 25 mm/h.
4. **Gaemi at 20 mm/h reproduces the earlier run exactly** (same peak MAE 0.252 m, CSI 0.81).
   The new scoring keeps only the sensor records inside the run window and leaves out sensors
   with no record there. For Gaemi this changes nothing.
5. **Data quality (found after the runs; not used to change anything).** Some sensors read
   0 to 3 cm for a whole year: FL0002, FL0003 and FL0039 in 2023 (0.0 cm all year), FL0001,
   FL0002 and FL0039 in 2025 (0.0 cm), RV1053 in 2025 (max 3.1 cm). In 2025-07-06 the model floods
   RV1053, RV1058 and FL0075 (0.20 to 0.43 m) where the sensors read 0.0 cm. A dead sensor and a
   real "no flood" look the same in the data. Test: check these sensors against the Kaohsiung
   flood reports of the same days.

## Step 3c: validation (six events, q_s fixed at 15 mm/h)

Parameters fixed: q_s = 15 mm/h from step 3b, n = 0.03, sea level 0.6 m. No parameter changed
after these runs. Pass criteria: `CALVAL_PLAN.md` (Archi must still confirm them).
Command: `python calval.py validate`, then `python calval.py report`. Figure: `figures/15_calval.png`.

Model value street level; threshold 0.10 m; "within 0.10 m" = share of sensors with
|model peak - observed peak| <= 0.10 m:

| event | role | sensors | obs flooded | model flooded | H/M/F | within 0.10 m | peak MAE [m] | peak bias [m] | pass |
|---|---|---|---|---|---|---|---|---|---|
| krathon | flood | 16 | 12 | 15 | 11/1/4 | 0.19 | 0.255 | +0.089 | no |
| ev20250826 | flood | 12 | 3 | 7 | 1/2/6 | 0.42 | 0.116 | +0.066 | no |
| ev20230915 | flood | 11 | 3 | 8 | 2/1/6 | 0.27 | 0.169 | +0.149 | no |
| ev20230604 | no flood | 11 | 0 | 8 | 0/0/8 | 0.27 | 0.188 | +0.188 | no |
| ev20240707 | no flood | 16 | 0 | 11 | 0/0/11 | 0.38 | 0.129 | +0.120 | no |
| ev20241115 | no flood | 16 | 0 | 9 | 0/0/9 | 0.44 | 0.114 | +0.111 | no |

**Result: the validation fails.** 0 of 3 flood events and 0 of 3 no-flood events pass.
The centre-cell value also fails every event. Krathon without FL0003 also fails
(within 0.10 m: 0.20, 3 false alarms).

What the validation shows:

1. **The model floods streets that stayed dry.** In the three no-flood events the model floods
   8 to 11 sensors. The observed peaks are all below 0.10 m. The rain in these events
   (44.7 to 87.5 mm box mean in the window) stays above 15 mm/h for 1 to 2 hours. With a 15 mm/h
   sink, every such hour ponds water. The real streets drained it.
2. **The same error appears in the short flood events.** In 2025-08-26 and 2023-09-15 the model
   floods 7 and 8 sensors; 3 were observed flooded. The arrival time of the hits is close
   (bias +0.04 h and -0.09 h).
3. **Krathon, the large event, is better on flooded or not.** 11 of 12 flooded sensors are hits,
   but only 3 of 16 sensors are within 0.10 m. The arrival is 2.2 h early.
4. **This agrees with the stationarity failure of step 3b.** Gaemi (long, 440.5 mm in 20 h)
   wants 15 mm/h. The shorter events want more. Guess: the sewers carry much more than 15 mm/h
   when the outfalls are free (short storms, low river), and much less when the Love River and
   the sea are high (long typhoon rain). One constant sink cannot do both. Test: add an outfall
   backwater rule (sink falls when the model river level is high) and calibrate again on
   Gaemi and 2025-07-06. Then validate on the same six events.
5. **The depth criterion is stricter than the calibration fit.** Even the two calibration events
   at 15 mm/h have only 0.44 (Gaemi) and 0.18 (2025-07-06) of their sensors within 0.10 m. So P1
   (at least half within 0.10 m) is out of reach for this model on any event. The criterion
   comes from 1D sewer models. Archi must decide if it is right for a 20 m surface model.
6. **A test run before the calibration.** Before the calibration I ran 2024-07-07 at 20 mm/h to
   test the pipeline (`event_ev20240707_tide0.6_sewer20_r10.json`). It gave 10 false alarms.
   The plan was already committed, and nothing changed after this run. I report it here.

## Claims and evidence

Each claim has one evidence type. Verification: the code solves the equations correctly.
Calibration: a parameter set from observations. Validation: fixed parameters against
observations that no parameter used. A calibration result is not evidence that the model is right.
`ARCHITECTURE.md` explains the blocks and the decisions behind these claims.

| Claim | Type | Evidence |
|---|---|---|
| The solver conserves mass and keeps a lake at rest | Verification | Gate 1, `test_core.py` |
| The solver converges to analytic dam breaks | Verification | Gate 2a, `verify.py` |
| Friction and thin rain films are correct with order 2 | Verification | Gate 2b, `verify_friction.py`, `verify_rain_slope.py` |
| The solver agrees with ANUGA and the EA benchmark models | Verification (code to code) | Gates 2c to 2e |
| The Numba kernel gives the NumPy result | Verification | `test_core.py` |
| The sewer sink rate for Kaohsiung is 15 mm/h | Calibration | Step 3b, Gaemi and 2025-07-06 |
| The Gaemi agreement with the sensors | Calibration (same data that set the sink) | Step 3, FINDINGS F1 |
| The model predicts floods on new events | Validation: **fails** | Step 3c, six events |

## Errors that I found in my own output

The verification chain caught each of these. Each one gave a plausible result before the test.

1. **Wrong analytic reference.** The first Stoker formula missed a square. The grid study showed it: the error did not fall. The analytic profile also lost 4% of the water. Lesson: check the reference against a conservation law before you judge a model with it.
2. **False backwater at the open outlet.** The ghost cell copied the bed, so the last face had no bed step. Water piled up near the outlet. Fix: continue the bed slope into the ghost cell.
3. **Steady state that depends on dt, twice.** First, the friction speed came from the provisional discharge after the flux step. Second, in order 2, friction came once after both Heun stages, so stage 2 moved water that friction had not slowed. Both gave a steady depth that changed with the time step. Fix: speed from the start of the stage, friction inside each stage. The second fix also reduced the rain-film error at 20 m from 0.351 to 0.005.
4. **Wall leak in order 2.** The ghost cell had zero slope, so the two face states at a wall were not mirror images. 184 m^3 entered a closed basin. Fix: mirrored ghost slopes.
5. **Negative depths in order 2 at CFL 0.25.** The CFL estimate uses |u| + c, but a front into a dry cell moves at u + 2c. Fix: repeat such a step with dt/2.
6. **A wrong guess of mine.** I first blamed the open boundary for the 0.5% order 2 error in the uniform flow test. The fix there did not change the number. A term-by-term balance then showed the real cause (item 3).
7. **A constant with hidden units.** The Froude similarity test showed that `H_DRY` is a fixed length (gate 2e). It is not a bug, but it is the only part of the scheme that does not scale. Now a test documents it.
8. **My own misreading of the report graphs.** I first read the 6A G6 level at 30 s as 0.20 m. A zoomed copy of the figure shows about 0.163 m. I also read the 6B G6 level at 120 s from the plateau before a steep fall (4.3 m); the curves at 120 s are at about 3.7 to 3.9 m. Now I read reference values only on flat parts of the curves and from zoomed figures.
9. **Two more wrong guesses, on EA Test 2 point 5.** I guessed that the 20 m block mean lowers a sill, and later that the dry-depth threshold lets a film move. A point-sampled bed and H_DRY = 1 mm both left the arrival time almost unchanged. See gate 2d.
10. **An open boundary that makes water (step 3).** The "open" side continues the bed slope into the ghost cell and copies the depth. Where the bed rises out of the box, the ghost water level is higher than the edge cell, so water flows in, and more water makes more inflow. The first 1 h synthetic run on the Kaohsiung box took in 1.8e7 m^3 through the edges against 1.0e6 m^3 of rain. The mass budget still closed, because the budget counts boundary flux. So mass conservation alone did not catch it; the size of the boundary term did. Fix: a new "outflow" side (flat ghost bed, outward velocity only). A test shows that "open" takes water in on a bowl and "outflow" does not.
11. **Bridges as dams (step 3).** The LiDAR DTM keeps the Love River bridge decks (1.7 to 5.7 m) across a channel at about 0.1 m. In the model they cut the river into closed ponds. `event.py` finds the blocked reaches and opens a least-cost path through them (114 cells with the corner fix). The OSM check found that 12 of them are not near any bridge or waterway: the path cut through ground to join a low area to the river.
12. **A sink that drains the river (step 3).** With the design sink, the sewer sink removed more water than the rain gave. The budget closed, so mass conservation did not catch it; the size of the sink term against the rain did. The sink acted on the river cells, and the tidal cells refilled them. Fix: no sink in the channel cells.

## Limits and parts not verified

- Rain-on-grid at 20 m: the order 2 result on a uniform slope is good, but real terrain has curvature and micro-topography that a 20 m grid cannot see.
- EA reference values are read by eye from graphs. Test 8A is not in the public data set.
- EA Test 5 ran only at the specified 50 m grid. Test 6 ran only at the specified grids.
- One machine for the speed numbers. The wall times of the EA runs were measured while other runs shared the CPU.
- No sewer, no buildings, no 3D effects near breaches. See the blueprint.

## Files

| File | Content |
|---|---|
| `swe2d.py` | Solver core |
| `swe2d_numba.py` | Numba kernels for the same scheme (faster backend) |
| `analytic.py` | Ritter and Stoker solutions |
| `cases.py` | Gate 1 cases and the synthetic beds |
| `test_core.py` | Automatic tests (pytest), both orders |
| `verify.py` | Gate 1 numbers, gate 2a dam breaks, speed |
| `verify_friction.py` | Gate 2b friction tests |
| `verify_rain_slope.py` | Gate 2b thin rain-fed film |
| `anuga_check.py` | Gate 2c cross-check with ANUGA |
| `ea_tests.py` | Gate 2d EA Tests 2 and 4 (downloads the data to `data/`, not committed) |
| `ea_dambreak.py` | Gate 2e EA Tests 5, 6A, 6B and the Froude similarity check |
| `catchment.py` | Step 3 bed: crop of the MOI DTM, depression and edge checks |
| `event.py` | Step 3 events: bed conditioning, rain field, sea level, Gaemi run and comparison |
| `metrics.py` | Peak depth error, CSI, arrival and peak time |
| `test_metrics.py` | Tests for the metrics and the bed conditioning |
| `events/kaemi/` | Gaemi rain and sensor data, with DATA_SOURCES.md |
| `run_all.sh` | Runs everything, about 5 hours with Numba on 4 cores |
