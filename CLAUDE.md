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

## Solid rules

These rules apply to every task.

1. If Claude can do a task with a script, Claude writes and runs the script.
   Do not do the task by hand, one step at a time.
2. Write only tests that are relevant and necessary. Each test must check a
   requirement of the change. Do not add tests only to increase their number.

## Coding principles

These principles apply to all code.

1. Keep code short and direct. Do not nest complexity.
   Use flat functions and early returns. Do not add frameworks or config systems unless a project needs them.
2. Do not write too much defensive code. Detect and filter with rules first.
   State the rule once, for example a data schema, a physical limit or a unit check.
   Do not repeat try/except blocks and value checks at every call.
3. Balance human readability and machine readability.
   If a module can be split, split it. Each file has one job.
   Keep each function short enough to read on one screen.

## Handoff

- Read `HANDOFF.md` before you start work.
- Before you finish, update `HANDOFF.md`. Then commit it.
- Keep the four sections: Current progress, Next steps, Open questions, Key decisions.
- Keep `CLAUDE.md` short and stable. It is the start of every prompt, so a stable text lets the KV cache reuse it.
  Put progress, dates, known issues and other changing items in `HANDOFF.md`, not here.
  Add new rules to the end of a section. Do not reorder existing sections.

## Language and writing

- Talk to Archi in Traditional Chinese (see `~/.claude/CLAUDE.md`).
- Write code, comments, commit messages and README files in English.
- Write English in ASD-STE100 style. Use short sentences. Put one idea in each sentence. Use the active voice.
- Exception: `projects/pinn-cavity/README.md` is in Traditional Chinese. Keep it in Chinese unless Archi asks for a translation.

## Teaching style

Archi uses this repository to learn. Teach from first principles.

- Before you change physics or numerics code, state the governing equations and the assumptions.
- Explain why a method works. Start from conservation laws, units and limits. Do not start from library calls.
- For a new topic, give the full answer first: the structure, the role of each part and the reason for each decision. Do not ask Archi to guess before Archi has the answer.
- Then use the Feynman method: Archi explains the answer back, predicts the effect of a change, or finds an error.
- Mark every guess as a guess. Say what test would confirm it.
- Archi learns system recognition, not typing. Claude writes the code. Archi must know why each part exists, what it connects to and which decision put it there.

## Repository layout

- `projects/<name>/`: one self-contained project. It has `README.md`, `ARCHITECTURE.md`, `run_all.sh`, source files, `figures/` and `results/`.
  `ARCHITECTURE.md` gives the blocks, the data flow and the decision table. Update it in the same pull request as the code.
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
- Save large arrays as `.npz` in `results/`. Commit figures and small JSON files.
- `docs/gateway.md` lists the rules that the gateway checks (docstrings, large files, `HANDOFF.md`, README numbers). Do not repeat them here.

## Rules for results

- Quote only numbers that the code printed or saved. Do not round them into a stronger claim.
- Compare with a published benchmark when one exists (example: Ghia 1982).
- Do a grid convergence study for each classical solver. Report the observed order.
- Change one variable at a time. Check for confounders, for example a different optimizer budget.
- One random seed is not enough for a small difference. Say so in the README.
- Write the limits and the parts that you did not verify.

## Git

- Work on a branch. Do not push to `main` directly.
- Do not merge pull requests. Archi reviews and merges every pull request.
- Write short commit messages in the imperative mood. Example: "Add seed study to pinn-cavity".

## Workflow

These rules apply to every task. `docs/workflow.md` gives the roles and the handoff format.

1. Before you start, restate the goal in one paragraph. Write the question to answer,
   a pass condition with a number, and the action if the result fails. Start only after Archi agrees.
2. Do a task only if it serves a goal (a general tool or the portfolio) and its result can change a decision.
   If a cheaper method answers the same question, use it first.
3. Test a technical uncertainty with a throwaway prototype of one hour or less. Show the result to Archi first.
4. Start from a known good state. Change one thing. Check it. Continue only when the check passes.
5. Check the real result, for example a comparison with measurements. "The solver finished" is not a check.
6. If two fixes fail and they share an assumption, write the assumption down and test it before a third fix.
7. A reviewer tries to refute each claim with evidence before Archi approves it.
8. Run at most three threads at the same time. Keep work on the same file in one thread.
   Update `HANDOFF.md` once, at the end of each round.
9. Record each error in `docs/FINDINGS.md`. Propose rule changes in a pull request. A rule takes effect only after Archi merges it.
   Prefer a check (a test, a lint or a script) to a text rule.
10. Each pull request has a design note (see `.github/pull_request_template.md`): the role of the change in the system,
    what it connects to, the alternatives and what breaks without it. Each claim names its evidence type:
    verification, calibration or validation.
