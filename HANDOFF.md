# HANDOFF

This file passes work between sessions.
Local Claude Code and the claude.ai project "FLUID MECHANICS" both use it.
Read it before you start work. Update it and commit it before you stop.

Last update: 2026-12-13

## Current progress

- The repository moved to GitHub. Work now continues in local Claude Code.
- Project `pinn-cavity` is in `projects/pinn-cavity/`.
  - The FD solver is validated against Ghia 1982. Observed order is p = 1.96.
  - Four PINN runs are complete. Figures and small JSON results are committed.
  - Re=100 gives 9.4% relative L2 error. Re=1000 gives 89% error.
- `run_all.sh` was not run again in full after the move to this repository.
  The committed figures and JSON files come from the earlier runs.
- The `.npz` files are not in the repository. `analyze.py` needs them.

## Next steps

1. Run the FD part only, as a quick check: `cd projects/pinn-cavity && python fd_solver.py 33 100`.
2. Ask Archi before you start the full `run_all.sh`. It takes about 1.5 hours.
3. Add `lbfgs_iters` to the run JSON in `pinn.py`.
4. Start a seed study for the PINN runs. Each setting has one seed only.
5. Later: set up Docker for OpenFOAM and SU2 work.

## Open questions

- Do the committed numbers reproduce after a full `run_all.sh`? Not verified yet.
- How many seeds are necessary to show a real difference between the PINN settings?
- Which Docker images to use for OpenFOAM and SU2? Not decided.
- Which project comes after `pinn-cavity`? Not decided.

## Key decisions

- This repository holds code, results and portfolio text only.
  Short learning notes go in `notes/`. Long lessons stay in the claude.ai project.
- Validate the classical solver first. Then use it to measure the ML model.
- Do not push to `main` directly. Work on a branch.
- Write repository text in English, ASD-STE100 style.
  Exception: `projects/pinn-cavity/README.md` stays in Traditional Chinese.
- Docker is for OpenFOAM and SU2 work later. It is not set up now.
