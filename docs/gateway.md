# Merge gateway

Agents merge their own pull requests. The gateway decides if a merge is allowed.
GitHub runs the gateway, not the agent. An agent report "all tests pass" does not count.

Full design: claude.ai doc "Agent 自動合併 gateway 規格" (2026-12-28).

## Checks on every pull request (all must pass)

| Job | What it checks | Script |
|---|---|---|
| `gate-a-hygiene` | Lint (syntax errors, undefined names). No `.npz`/`.npy`/`.h5`/`.ckpt` files and no file over 5 MB. Each changed `.py` file starts with a docstring. `HANDOFF.md` changes. At most 800 changed text lines. No existing test function disappears. | `gateway/check_hygiene.py`, `gateway/check_tests.py` |
| `gate-b-physics` | `pytest` for each `test_*.py` file in its own process, protected files first: flood-sim conservation and verification tests, pinn-cavity FD solver against `metrics.json` and Ghia 1982. | `gateway/run_tests.py` |
| `gate-c-numbers` | Each marked README number agrees with its results JSON. A change to `results/*.json` also changes the README. | `gateway/check_numbers.py` |

Gate A also prints warnings for README numbers that have no marker. Warnings do not block.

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

## Planned next steps

- PR 3: nightly full run, golden values, and `gate-nightly-clear`. That job fails while an issue with
  the label `nightly-failure` is open.
