# CFD x AI Portfolio: flood simulator

This repository shows work for a CFD x AI application engineer role.
The main project is a flood inundation simulator for urban planners.
The main rule: a low ML loss does not prove a correct answer.
A trusted, verified reference solution must come first.

## Main project: flood simulator

Folder: [projects/flood-sim](projects/flood-sim/).

The first user is an urban planner. A planner asks "what happens if this rain falls?"
The planner compares two scenarios, for example with and without a detention pond.

The work follows a product path: idea, design, build, verify, deploy.

| Step | Content | Status |
|---|---|---|
| 1 | Solver core: 2D shallow water equations, finite volume, HLL flux, hydrostatic reconstruction, rain, infiltration, Manning friction, wet/dry | Done |
| 2 | Verification chain: conservation, analytic dam breaks, friction, ANUGA cross-check, Environment Agency (EA) benchmark tests 2, 4, 5 and 6 | Done |
| 3 | Real catchment and one real event (Kaohsiung, Typhoon Gaemi) | In progress |
| 4 to 6 | Scenario comparison for planners, speed-up (an FNO only if the solver is too slow), deployment | Not started |

### Verification chain

```
analytic solutions + EA benchmark + ANUGA --verify--> own SWE solver --reference for--> later ML surrogate
```

- Mass: the relative volume error is <!--m:projects/flood-sim/results/verification.json:rain_basin.relative_mass_error-->3.6e-16 in a closed basin with rain.
- Thin rain-fed film on a 20 m grid: order 1 gives a <!--m:projects/flood-sim/results/rain_slope.json:swe2d_order1[0].rel_l1_error-->48% error. Order 2 gives <!--m:projects/flood-sim/results/rain_slope.json:swe2d_order2[0].rel_l1_error-->0.5%.
  This was the main finding. Order 2 is now the default.
- EA Test 5 (dam break along a real valley): all 7 peak levels are inside the full-model range.
- The project README lists 9 errors that I found in my own output.

Details, limits and open questions: [projects/flood-sim/README.md](projects/flood-sim/README.md).

## Earlier project: PINN on the lid-driven cavity

Folder: [projects/pinn-cavity](projects/pinn-cavity/) (README in Traditional Chinese).

Question: can you trust a PINN on the lid-driven cavity?
Re=100 gives <!--m:projects/pinn-cavity/results/metrics.json:pinn[tag=re100_w1].rel_L2-->9.4% relative L2 error.
Re=1000 gives <!--m:projects/pinn-cavity/results/metrics.json:pinn[tag=re1000_w1].rel_L2-->89% error.
The mean residual is almost the same in both cases. So the residual cannot tell a good solution from a bad one.
The FD reference solver is validated against Ghia 1982 (observed order p = 1.96).

## Merge gateway

Archi reviews and merges every pull request. Agents do not merge. GitHub Actions runs three gates first: hygiene, physics tests and README numbers.
The numbers in this README have markers, so gate C checks them against the results JSON files.
See [docs/gateway.md](docs/gateway.md).

## Repository layout

```
.
├── README.md            This file
├── HANDOFF.md           Handoff between sessions
├── CLAUDE.md            Instructions for Claude Code
├── requirements.txt     Python packages
├── docs/                Gateway rules and reference lists
├── gateway/             Gate scripts and their tests
├── notes/               Short learning notes
└── projects/
    ├── flood-sim/       Main project: flood simulator
    └── pinn-cavity/     Earlier project: PINN study
```

Each project has `README.md`, `run_all.sh`, source files, `figures/` and `results/`.
Large `.npz` files are not committed.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd projects/flood-sim && pytest -q     # fast checks
bash run_all.sh                        # full verification chain, about 1.5 hours with Numba on 4 cores
```

No GPU is necessary.

## Skills shown

- Numerical simulation: finite volume, Riemann solvers, well-balanced schemes, grid convergence, benchmark validation.
- Physics judgment: which error matters for the user (for example, thin films on coarse grids).
- Physics-informed ML: PINN set-up, loss weights, optimizer budget, failure analysis.
- Scientific honesty: confounder control, single-seed limits, a list of errors in my own output.
