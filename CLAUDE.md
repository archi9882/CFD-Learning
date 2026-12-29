# CLAUDE.md

## Goal

This repository is a portfolio for a CFD x AI application engineer job.
The owner is Archi. Archi knows some CFD and some AI. Archi wants to become an expert.
Each project must show three things:

1. Physics judgment. Know which errors and simplifications matter.
2. A verification chain. Validate the classical solver first. Then use it to measure the ML model.
3. The ability to find errors in AI output, including your own output.

Long learning notes and lessons stay in the claude.ai project "FLUID MECHANICS".
This repository holds code, results, portfolio text and short notes in `notes/`.

## Solid rules (Archi, 2026-12-28)

These rules apply to every task.

1. If Claude can do a task with a script, Claude writes and runs the script.
   Do not do the task by hand, one step at a time.
2. Write only tests that are relevant and necessary. Each test must check a
   requirement of the change. Do not add tests only to increase their number.

## Handoff

- Read `HANDOFF.md` before you start work.
- Before you finish, update `HANDOFF.md`. Then commit it.
- Keep the four sections: Current progress, Next steps, Open questions, Key decisions.

## Language and writing

- Talk to Archi in Traditional Chinese (see `~/.claude/CLAUDE.md`).
- Write code, comments, commit messages and README files in English.
- Write English in ASD-STE100 style. Use short sentences. Put one idea in each sentence. Use the active voice.
- Exception: `projects/pinn-cavity/README.md` is in Traditional Chinese. Keep it in Chinese unless Archi asks for a translation.

## Teaching style

Archi uses this repository to learn. Teach from first principles.

- Before you change physics or numerics code, state the governing equations and the assumptions.
- Explain why a method works. Start from conservation laws, units and limits. Do not start from library calls.
- Use the Feynman method. When a result is surprising, ask Archi to explain the cause first. Then give hints. Give the full answer only if Archi asks or is stuck.
- Mark every guess as a guess. Say what test would confirm it.

## Repository layout

- `projects/<name>/`: one self-contained project. It has `README.md`, `run_all.sh`, source files, `figures/` and `results/`.
- `docs/`: reference lists. `docs/data_tools.md` lists the data download tools. Read it before you search for data.
- `notes/`: short learning notes. See `notes/README.md`.
- `HANDOFF.md`: the handoff file between sessions.
- `requirements.txt`: packages for all projects.

## How to run pinn-cavity

```bash
source .venv/bin/activate            # create it first: python -m venv .venv && pip install -r requirements.txt
bash projects/pinn-cavity/run_all.sh
```

- `run_all.sh` runs these steps in sequence: FD grid study (33, 65, 129 at Re=100), FD reference (257 at Re=1000), four PINN runs, then `analyze.py`.
- The full run takes about 1.5 hours on a CPU. The PINN runs take most of the time.
- For a quick check, run only the FD part: `cd projects/pinn-cavity && python fd_solver.py 33 100`.
- Run single parts from inside `projects/pinn-cavity/`. The scripts use relative paths (`results/`, `figures/`).
- `pinn.py` arguments: `Re tag [bc_weight] [adam_iters]`. The environment variable `LBFGS` sets the L-BFGS steps.
- `DDE_BACKEND=pytorch` also works. Do not change the code for this.

Do not start the full `run_all.sh` without asking Archi. It is long.

## Code conventions

- Python 3. Use numpy and scipy for solvers. Use matplotlib with the `Agg` backend for figures.
- Each script starts with a docstring. The docstring gives the equations, the boundary conditions and the usage line.
- Use nondimensional variables. Write the governing equations in the docstring.
- Set random seeds. Record every training setting in the run JSON file.
- Keep scripts short and direct. Do not add frameworks or config systems unless a project needs them.
- Save large arrays as `.npz` in `results/`. Do not commit them. Commit figures and small JSON files.

## Rules for results

- Quote only numbers that the code printed or saved. Do not round them into a stronger claim.
- Compare with a published benchmark when one exists (example: Ghia 1982).
- Do a grid convergence study for each classical solver. Report the observed order.
- Change one variable at a time. Check for confounders, for example a different optimizer budget.
- One random seed is not enough for a small difference. Say so in the README.
- Write the limits and the parts that you did not verify.

## Known issues (pinn-cavity)

- The run JSON files do not record the L-BFGS step count. Add `lbfgs_iters` to the JSON in `pinn.py`.
- Each PINN setting has one seed only. A seed study is open work.
- The `.npz` files are not in the repository. Run `run_all.sh` to make them again before you run `analyze.py`.

## Git

- Work on a branch. Do not push to `main` directly.
- Do not merge pull requests. Archi reviews and merges every pull request.
- Write short commit messages in the imperative mood. Example: "Add seed study to pinn-cavity".
