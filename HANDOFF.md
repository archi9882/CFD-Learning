# HANDOFF

This file passes work between sessions.
Local Claude Code and the claude.ai project "FLUID MECHANICS" both use it.
Read it before you start work. Update it and commit it before you stop.

Last update: 2026-12-23

## Current progress

- The repository moved to GitHub. Work now continues in local Claude Code.
- Project `pinn-cavity` is in `projects/pinn-cavity/`.
  - The FD solver is validated against Ghia 1982. Observed order is p = 1.96.
  - Four PINN runs are complete. Figures and small JSON results are committed.
  - Re=100 gives 9.4% relative L2 error. Re=1000 gives 89% error.
- `run_all.sh` was not run again in full after the move to this repository.
  The committed figures and JSON files come from the earlier runs.
- The `.npz` files are not in the repository. `analyze.py` needs them.
- Project `flood-sim` is in `projects/flood-sim/`. Blueprint step 1 is done.
  - 2D first-order finite volume solver: HLL flux, hydrostatic reconstruction, rain,
    infiltration, semi-implicit Manning friction, wet/dry. NumPy only.
  - Gate 1 passes: lake at rest with dry islands and mass budgets close at about 1e-16.
    A mutation test shows that the lake test can fail.
  - Gate 2a passes: Ritter and Stoker dam breaks converge. Observed order 0.60 to 0.84.
  - Speed: 5.3e6 to 5.4e6 cell updates/s. Estimate for the 5 km / 20 m / 6 h case: about 3.5 min.
  - `bash projects/flood-sim/run_all.sh` runs everything in under 1 minute.

## Next steps

1. Run the FD part only, as a quick check: `cd projects/pinn-cavity && python fd_solver.py 33 100`.
2. Ask Archi before you start the full `run_all.sh`. It takes about 1.5 hours.
3. Add `lbfgs_iters` to the run JSON in `pinn.py`.
4. Start a seed study for the PINN runs. Each setting has one seed only.
5. Flood simulator, step 2: verify friction against an analytic case, then the
   Environment Agency 2D tests 2, 5, 6, 8A, then an ANUGA cross-check.
6. Later: set up Docker for OpenFOAM and SU2 work.

## Open questions

- Do the committed numbers reproduce after a full `run_all.sh`? Not verified yet.
- How many seeds are necessary to show a real difference between the PINN settings?
- Which Docker images to use for OpenFOAM and SU2? Not decided.
- Flood simulator: which catchment comes first? Not decided.
- Flood simulator: which coordinate system does the 20 m DTM use? Read the header file.
- Flood simulator: how long can a planner wait for one result? If under about 4 min, add Numba before an FNO.

## Key decisions

- This repository holds code, results and portfolio text only.
  Short learning notes go in `notes/`. Long lessons stay in the claude.ai project.
- Validate the classical solver first. Then use it to measure the ML model.
- Do not push to `main` directly. Work on a branch.
- Write repository text in English, ASD-STE100 style.
  Exception: `projects/pinn-cavity/README.md` stays in Traditional Chinese.
- Docker is for OpenFOAM and SU2 work later. It is not set up now.
- Flood simulator: own finite volume solver first, then a check against ANUGA.
  Add an FNO only if the validated solver is too slow. Archi approved the start (2026-12-23).
- Flood simulator units are SI, not nondimensional. Manning n and rain data are dimensional.
- Flood simulator, first user: urban planners (decided by Archi, 2026-12-23).
  They compare scenarios, for example with and without a detention pond.
  So version 1 must show two scenarios side by side and a depth difference map.
  Emergency responders are the candidate user for version 2. Only they need fast answers, so an FNO waits until then.
