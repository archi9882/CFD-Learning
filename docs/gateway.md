# Merge gateway

Archi reviews and merges every pull request. Agents do not merge (decision, Archi, 2026-12-28).
The gateway decides if a merge is allowed.
GitHub runs the gateway, not the agent. An agent report "all tests pass" does not count.

Full design: claude.ai doc "Agent 自動合併 gateway 規格" (2026-12-28).

## Checks on every pull request (all must pass)

| Job | What it checks | Script |
|---|---|---|
| `gate-a-hygiene` | Lint (syntax errors, undefined names). No `.npz`/`.npy`/`.h5`/`.ckpt` files and no file over 5 MB. Each changed `.py` file starts with a docstring. `HANDOFF.md` changes. Prints the number of changed text lines (no limit since 2026-12-29). No existing test function disappears. | `gateway/check_hygiene.py`, `gateway/check_tests.py` |
| `gate-b-physics` | `pytest` for each `test_*.py` file in its own process, protected files first: flood-sim conservation and verification tests, pinn-cavity FD solver against `metrics.json` and Ghia 1982. | `gateway/run_tests.py` |
| `gate-full-run-clear` | No open `full-run-failure` issue, or this PR is a `full-run-fix` PR that changes only `projects/` and `HANDOFF.md`. | `.github/workflows/gateway.yml` |
| `gate-c-numbers` | Each marked README number agrees with its results JSON. A change to `results/*.json` also changes the README. | `gateway/check_numbers.py` |

Gate A also prints warnings. Warnings do not block.

- A README number has no marker.
- The module graph in a project `ARCHITECTURE.md` differs from the code (`tools/import_graph.py`).

## How to mark a README number

Put an HTML comment right before the number:

```
<!--m:results/metrics.json:pinn[tag=re100_w1].rel_L2-->9.4%
```

The path is relative to the README folder. A `%` means the JSON value times 100.
The JSON value, rounded to the digits shown, must equal the number shown.
See the docstring of `gateway/check_numbers.py` for all forms.

## Run the gates locally

```bash
ruff check --select E9,F63,F7,F82 .
pytest -q gateway/
python gateway/check_hygiene.py origin/main
python gateway/check_numbers.py origin/main
(cd projects/flood-sim && pytest -q); (cd projects/pinn-cavity && pytest -q)
```

## Ruleset on `main` (Archi sets this once, in the GitHub web page)

The workflow alone does not block a merge. A ruleset makes the checks required.
An agent cannot do this step: the Claude GitHub App has no administration permission (guess; to be verified).

1. Open Settings > Rules > Rulesets > New ruleset > New branch ruleset.
2. Name: `main gateway`. Enforcement status: Active.
3. Bypass list: leave it empty. Agents act with your account, so a bypass for you is also a bypass for them.
4. Target branches: Add target > Include default branch.
5. Turn on these rules:
   - Restrict deletions.
   - Block force pushes.
   - Require a pull request before merging. Required approvals: 0.
   - Require status checks to pass. Add `gate-a-hygiene`, `gate-b-physics` and `gate-c-numbers`.
     Turn on "Require branches to be up to date before merging".
6. Save.

The jobs appear in the status check list only after they ran once. Merge this pull request first, or
let its checks run, then add them.

## Protected files (CODEOWNERS)

`.github/CODEOWNERS` lists the files that an agent must not change alone: `.github/`, `gateway/`,
`CLAUDE.md`, pytest configuration files and each existing test file by name.
A pull request that changes one of them waits for Archi's review. Other pull requests do not.

Decision (Archi, 2026-12-28): agents may add test files without review. A new test file is not
in CODEOWNERS, so it does not need review. Two rules keep this safe:

- `check_tests.py` fails if a test function on `main` disappears (deleted, renamed, or its file deleted).
- `run_tests.py` runs each test file in its own process, protected files first. A new test
  cannot monkeypatch the code that a protected test checks.

Risk that stays: a new test can be weak (it almost never fails). It does not make the gate
looser, but it does not make it stronger. Archi reviews new test files from time to time and
adds them to CODEOWNERS.

### Ruleset change for CODEOWNERS (Archi, once, after this file is on main)

Settings > Rules > Rulesets > `main gateway` > Require a pull request before merging >
turn on **Require review from Code Owners**. Save.

### How Archi changes a protected file

Agents open pull requests with Archi's account, so Archi is the author and GitHub does not let
an author approve. To merge a pull request that changes a protected file:

1. Read the diff.
2. Set the ruleset `main gateway` to Disabled.
3. Merge the pull request (the gates A, B and C must still be green; check by eye).
4. Set the ruleset back to Active at once.

## Full run and golden values (gate D)

`.github/workflows/full-run.yml` runs `projects/flood-sim/run_all.sh` (about 1.5 hours) and then
`gateway/check_golden.py`. It runs:

- after a merge to `main` that changes project code, `run_all.sh`, golden values or `requirements.txt`;
- every Monday 02:00 Taipei time, to catch drift of the unpinned packages;
- on a pull request that changes the full-run machinery itself (it does not block that PR);
- by hand (Actions > full-run > Run workflow).

Why: gate B runs small cases only. The README numbers come from the long scripts, and no pull
request runs those. Gate C checks README against JSON, but both can go stale together.

pinn-cavity is not in the full run. Gate B already checks its FD solver. The PINN runs have
one seed each, so no tolerance for them can be set yet.

### Golden entries have three classes

| Class | Where the answer comes from | Where the tolerance comes from | Detects |
|---|---|---|---|
| invariant | A conservation law (mass, lake at rest) | Round-off, about 1e-16 per step | Error |
| benchmark | Analytic solution or published data (Ritter, Stoker, EA Test 5) | The uncertainty of that answer | Error |
| regression | The last trusted run | Numerical noise only (backend, CPU) | Change, not error |

A regression snapshot can lock in a wrong answer. Its job is to make every change visible and
explained. The regression tolerance 1e-6 (relative) is provisional: set it from the noise floor
that the first runner run shows. Each entry carries a `why` text.

Found while writing the golden file: a guessed benchmark rule "Ritter order 2 has observed
order 0.7 to 1.3" failed on the committed results (0.41 on the finest grids). The README already
reports this drop. The rule now says only what the benchmark supports: the error falls with
refinement (every observed order > 0).

### When the full run fails

1. The workflow opens an issue with the label `full-run-failure` (or comments on the open one).
   The issue has a table of the failed entries and a link to the run.
2. While that issue is open, the gateway job `gate-full-run-clear` fails on every pull request.
3. A fix PR gets the label `full-run-fix`. It may change files under `projects/` and
   `HANDOFF.md` only. Gates A, B and C still apply.
4. After the fix merges, the full run starts again. When it passes, it closes the issue.

### Ruleset change for gate D (Archi, once)

Add `gate-full-run-clear` to the required status checks of the ruleset `main gateway`.
