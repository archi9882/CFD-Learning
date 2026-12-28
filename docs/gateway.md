# Merge gateway

Agents merge their own pull requests. The gateway decides if a merge is allowed.
GitHub runs the gateway, not the agent. An agent report "all tests pass" does not count.

Full design: claude.ai doc "Agent 自動合併 gateway 規格" (2026-12-28).

## Checks on every pull request (all must pass)

| Job | What it checks | Script |
|---|---|---|
| `gate-a-hygiene` | Lint (syntax errors, undefined names). No `.npz`/`.npy`/`.h5`/`.ckpt` files and no file over 5 MB. Each changed `.py` file starts with a docstring. `HANDOFF.md` changes. At most 800 changed text lines. | `gateway/check_hygiene.py` |
| `gate-b-physics` | `pytest` in each project that has `test_*.py`: flood-sim conservation and verification tests, pinn-cavity FD solver against `metrics.json` and Ghia 1982. | `projects/*/test_*.py` |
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

## Planned next steps

- PR 2: CODEOWNERS for `.github/`, `gateway/`, `CLAUDE.md`, tests and golden values, and a check that
  no existing test function disappears.
- PR 3: nightly full run, golden values, and `gate-nightly-clear`. That job fails while an issue with
  the label `nightly-failure` is open.
