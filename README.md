# CFD x AI Portfolio

This repository shows work for a CFD x AI application engineer role.
Each project has one question. Each project has a verification chain.
The main rule: a low ML loss does not prove a correct answer.
A trusted reference solution must come first.

## Projects

| Project | Question | Main result |
|---|---|---|
| [pinn-cavity](projects/pinn-cavity/) | Can you trust a PINN on the lid-driven cavity? | Re=100: 9.4% relative L2 error. Re=1000: 89% error (failure). Mean residual is almost the same in both cases, so the residual cannot tell a good solution from a bad one. |
| [flood-sim](projects/flood-sim/) | Can a small, self-written shallow water solver be trusted for flood scenarios? | Verification chain passes: conservation at 1e-16, analytic dam breaks and friction cases, ANUGA cross-check, EA Tests 2 and 4. Main finding: a first-order scheme gives about half the correct depth for thin rain-fed films on a 20 m grid; the second-order scheme reduces the error to 0.5% on a uniform-slope test. |

## Verification chain (pinn-cavity)

```
Ghia 1982 benchmark --validates--> own FD solver --reference for--> PINN
```

- The FD solver shows observed order p = 1.96 (theory: 2).
- The Richardson value of psi_min is -0.10353. Ghia gives -0.10342.

## Repository layout

```
.
├── README.md            This file
├── CLAUDE.md            Instructions for Claude Code
├── requirements.txt     Python packages
├── docs/                Notes and reference lists
│   └── related-repos.md
└── projects/
    └── pinn-cavity/     One folder per project
        ├── README.md    Question, method, results, limits
        ├── run_all.sh   Reproduces all results
        ├── *.py         Source code
        ├── figures/     Committed PNG figures
        └── results/     Small JSON results (large .npz files are not committed)
```

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash projects/pinn-cavity/run_all.sh
```

The full run takes about 1.5 hours on a laptop CPU.
No GPU is necessary.

## Skills shown

- Numerical simulation: finite differences, grid convergence, Richardson extrapolation, benchmark validation.
- Physics-informed ML: PINN set-up, loss weights, optimizer budget, failure analysis.
- Scientific judgment: confounder control, single-seed limits, honest error report.

## Planned projects

New projects go in `projects/<name>/` with the same structure.
