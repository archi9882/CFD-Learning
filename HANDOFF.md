# HANDOFF

This file passes work between sessions.
Local Claude Code and the claude.ai project "FLUID MECHANICS" both use it.
Read it before you start work. Update it and commit it before you stop.

Last update: 2026-12-30 (learning loop and ARCHITECTURE.md)

## Current progress

- 2026-12-30, archmap prototype: `tools/archmap/` builds one HTML page (layers, data path, decisions)
  from the code of a project and its `archmap.json`. Only `projects/flood-sim/archmap.json` exists.
  The three views are SVG diagrams (`figures.js`), in journal figure and architecture diagram style (Archi, 2026-12-30).
  Page: https://claude.ai/artifact/1MaSGdMisP7TPfRoXdMri1 . Rebuild:
  `python tools/archmap/build.py projects/flood-sim out.html`.
  Pass condition: Archi answers at least 4 of 5 questions in 10 minutes with the page only. Not tested yet.

- The repository moved to GitHub. Work now continues in local Claude Code.
- Project `pinn-cavity` is in `projects/pinn-cavity/`.
  - The FD solver is validated against Ghia 1982. Observed order is p = 1.96.
  - Four PINN runs are complete. Figures and small JSON results are committed.
  - Re=100 gives 9.4% relative L2 error. Re=1000 gives 89% error.
- `run_all.sh` was not run again in full after the move to this repository.
  The committed figures and JSON files come from the earlier runs.
- The `.npz` files are not in the repository. `analyze.py` needs them.
- Project `flood-sim` is in `projects/flood-sim/`. Blueprint steps 1 and 2 are done.
  - 2D finite volume solver: HLL flux, hydrostatic reconstruction, rain, infiltration,
    point inflow, semi-implicit Manning friction, wet/dry. Order 2 is the default
    (minmod reconstruction of h, eta, u, v and Heun). Backends: NumPy (reference) and
    Numba (`swe2d_numba.py`, default when installed, 6 to 7.5x faster on 4 cores; same
    result to 1e-12, checked by tests).
  - Gate 1: lake at rest and mass budgets close at about 1e-16, both orders.
  - Gate 2a: Ritter and Stoker dam breaks converge.
  - Gate 2b: friction decay exact; uniform flow exact with order 2; thin rain-fed film
    on a slope 0.5% error with order 2 on every grid from 20 m to 1.25 m.
    Order 1 gives about half the correct depth there. This was the main finding.
  - Gate 2c: difference to ANUGA 4.2.0 falls with refinement on the rain-basin case.
  - Gate 2d: EA Tests 2 and 4 agree with the report graphs (read by eye).
    Test 4 also ran at the specified 5 m grid: peak depths within 0.006 m.
    Test 2 point 5: the early arrival is a 1 mm film over the sills. It depends on the
    grid (20 m: 5.3 h, 10 m: 6.5 h; report 6 to 13 h). DEM sampling and H_DRY are not the cause.
  - Gate 2e: EA Test 5 (valley dam break): all 7 peak levels inside the full-model range.
    Test 6A (lab dam break, building): same range as the full models vs UCL measurements.
    Test 6B: G6 level within 0.02 m of the report curves.
  - Froude similarity check: H_DRY is the only constant with hidden units. A test covers it.
  - README section "Errors that I found in my own output" lists 9 items.
  - `bash projects/flood-sim/run_all.sh` runs everything in about 1.5 hours (Numba, 4 cores).
  - PR 6 (steps 1, 2, Numba, EA Tests 5 and 6) is merged.
  - Step 3 started. See `projects/flood-sim/SITE_SELECTION.md` (all-Taiwan comparison).
    Recommendation: Kaohsiung Sanmin / Love River basin, Typhoon Gaemi (July 2024).
    The first choice (Yongkang-Rende, Tainan) was rejected: Gaemi caused only 18 flood points
    there, and the first search covered only southern Taiwan. Box: x 176000-180980,
    y 2502000-2506980 (cell centres). `catchment.py crop` cut it from the MOI DTM that Archi
    pushed to branch `data/kaohsiung-dtm` (raw zip; do not merge that branch). The small crop
    is `projects/flood-sim/inputs/kaohsiung_sanmin_dtm20.asc.gz` (93 KB). LiDAR, original data
    date 2024-06-28, DTM date 2024-11-30. Closed depressions: 91 mm over the box; most of it is
    the Love River channel, which LiDAR sees at the water surface or with bridges across it.
  - `catchment.py` builds the bed. Stand-in: Copernicus GLO-30 (a DSM). It shows 363 mm of
    closed depressions over the box and a median slope of 0.048: buildings and trees make
    false walls. So a DSM is not usable for urban rain-on-grid. The MOI 20 m DTM is necessary.
  - Step 3 solver additions (PR 8): forced water level cells ("stage", for the tide) and an
    "outflow" side (flat ghost bed, outward velocity only). The old "open" side takes water in
    where the bed rises out of the box (1.8e7 m^3 in the first 1 h run). Tests cover both.
  - `event.py` conditions the bed (finds the Love River network, opens bridge decks and
    45-degree channels that touch only at corners), fills the river to sea level, runs Gaemi
    from the 14 CWA gauges (inverse distance), and compares with the 16 Civil IoT flood sensors
    in the box (`metrics.py`: peak depth error, CSI, arrival and peak time). Data comes from
    the data thread: `projects/flood-sim/events/kaemi/` (see its DATA_SOURCES.md; times UTC).
  - Gaemi runs (README step 3 table), official 10 min rain and official sensor files
    (2026-12-28). No sewer: arrival 6.8-7.4 h too early, peak bias +0.22 to +0.45 m, no
    recession. Sewer as a 20 mm/h sink: arrival bias -0.3 to -0.4 h, peak bias -0.16 m (street
    level) / +0.05 m (centre cell), CSI 0.81-0.87. The recession is still too slow. Sea level
    1.36 m instead of 0.6 m: +0.10 to +0.13 m at riverside sensors. The hourly-rain runs are
    kept as a cross-check (sink run arrival +0.3 h: the hourly mean hides bursts above 20 mm/h).
    Caveat: 20 mm/h comes from the same sensor data (onset rain rate), so it is a fit.

- Progress tracker for the flood simulator: https://claude.ai/artifact/XBK25B4gYywHe4hMNStZrH
  It shows the six blueprint steps. Update its JSON data block when a step or item changes.

- Merge gateway, part 1 (A, B, C) is merged (PR 9). The ruleset `main gateway` is active.
  A test PR (PR 11) with a wrong README number was refused by GitHub (HTTP 405).
- Merge gateway, part 2: CODEOWNERS, `gateway/check_tests.py` (tests only grow) and
  `gateway/run_tests.py` (one process per test file, protected files first). Merged (PR 12).
- Merge gateway, part 3: full run (gate D), `projects/flood-sim/golden/golden.json` (90 entries:
  15 invariant, 10 benchmark, 65 regression), `gateway/check_golden.py`, `gate-full-run-clear`.
  See `docs/gateway.md`. The regression tolerance 1e-6 is provisional.
  - Archi reviews and merges every PR. Agents do not merge. GitHub Actions runs the checks. Archi owns the gateway.
  - Gate C found an error in `projects/pinn-cavity/README.md`: the Re=1000 final loss was 3.3e-3.
    `metrics.json` gives 3.245e-3, which rounds to 3.2e-3. The README now says 3.2e-3.
  - New fast test `projects/pinn-cavity/test_fd.py` (about 15 s): FD 33 and 65 against `metrics.json` and Ghia.
  - The flood-sim README has no gate C markers yet. Add them after PR 8 merges, to avoid a conflict.

- Root `README.md` now puts the flood simulator first. pinn-cavity is the earlier project.
  Archi removed the items that are not about flood-sim from the claude.ai project shared folder.
  The repository code stays (Archi's decision). The root README numbers have gate C markers.

- Step 3 is merged in parts. Part b adds the bed crop (`catchment.py`), the site record,
  `metrics.py` and the Gaemi data files.

- Part c adds `event.py` (bed conditioning, rain field, Gaemi runner) and `test_metrics.py`.

- Part d adds the Gaemi results with the official 10 min rain and the README step 3 section.

- Part e adds the hourly-rain cross-check runs, the first 30 h run and the synthetic test run.

- Step 3 overnight work (2026-12-29, branch `claude/project-thread-q13gy0`, PR open, not merged):
  - Sewer design capacity from the NLMA storm sewer design guide (2020), table 3-4, Kaohsiung
    Horner fits. Sink = C i(t_c, T): 45.7 mm/h (2 yr) and 64.5 mm/h (5 yr), C 0.79, t_c 60 min
    (my choices). Gaemi with these sinks: CSI 0.71 and 0.07 (street level), flooded area 5.3 and
    1.1 km^2. A sewer at design capacity removes most of the flood; the sensors say the real
    system removed about a third of that (20 mm/h fit). The gap is open (backwater, pipe
    layout, inlets, pumps: guesses in the README).
  - Found: the sink also drained the river channel (sink 1.134e7 m^3 > rain 1.101e7 m^3 at
    64.5 mm/h; the tidal cells refilled it). Fixed 2026-12-29: no sink in the channel and
    carved cells. All 10 min runs with a sink ran again; metrics changed by 0.00-0.02 m in peak
    bias (64.5 mm/h centre cell: 3 hits instead of 2). The two hourly cross-check runs with a sink
    also ran again: peak bias changed by 0.00-0.02 m (street -0.18 and -0.12 m).
  - `bridges.py`: the 114 carve cells against 254 OSM ways (bridges, waterways). 48 bridge,
    49 narrow waterway, 3 culvert, 2 weir/dam, 12 none. The rerun without the 14 suspect cells
    is `gaemi_tide0.6_sewer20_r10_osmcarve`.
  - Tide and Love River stage: still missing. The cloud cannot reach CODIS, opendata.cwa.gov.tw,
    isohe.ihmt.gov.tw or www.motc.gov.tw. Kaohsiung WRB has only real-time pages.
  - `gaemi()` accepts a tide CSV (columns time, level_m) in place of the constant sea level.

- Data tools (2026-12-29): `tools/cwa.py` (CODIS hourly weather, CODIS station list, CWA tide
  statistics) and the list `docs/data_tools.md`. Read the list before a new data search.
  Kaohsiung tide station 1486, July 2024 (TWVD2001): highest 1.340 m, mean tide level 0.466 m.
  CODIS has no public tide series.

- `docs/FINDINGS.md` (2026-12-29) records the errors that Archi found in Claude's work.
  Entry F1: the Gaemi agreement with the 20 mm/h sink is calibration, not validation.
  The 0.00-0.02 m change after the sink fix is verification, not validation.
- Event inventory (2026-12-29): `projects/flood-sim/events/inventory/`. 47 rain events 2019-2025
  joined with the box flood sensors. Usable years 2023-06 to 2025-10. Only Gaemi and Krathon
  (2024-09-30, 78.0 cm) are large floods. Proposal for Archi (not decided): calibrate on Gaemi and
  2025-07-06; validate on Krathon, 2025-08-26, 2023-09-15 (flood) and 2023-06-04, 2024-07-07,
  2024-11-15 (no flood). Report: https://claude.ai/artifact/1uWzQyyhUiEzJwh9RkzRzu
- Generalisation roadmap (2026-12-29, plan only, no code change):
  https://claude.ai/artifact/EHW8ZK831AyLQU6UDS6oac
  The solver core is site-independent. 22 site-specific items are in catchment.py, event.py,
  bridges.py and the data scripts. 6 of them are hidden physics assumptions, for example
  "the sea is at the south or west edge" (event.py river_network and tidal_cells).
  Four phases: site config files, data pipeline, repeatable calibration with uncertainty,
  a second site with a blind run first.
- Calibration and validation event data (2026-12-30, PR 31): `projects/flood-sim/events/`
  (`EVENTS.md`, `events.json`, `build_events.py`). 7 new events next to Gaemi: 1 calibration
  (2025-07-06) and 6 validation events. Archi chose these defaults on 2026-12-29.
  The 10 min rain agrees with the CODIS hourly archive within 1 mm in every event hour.
- Calibration (2026-12-30, PR 32): plan and pass criteria fixed before the runs in
  `projects/flood-sim/CALVAL_PLAN.md` (Archi must confirm the criteria). Grid 10-40 mm/h on Gaemi
  and 2025-07-06: q_s = 15 mm/h (pooled street-level peak MAE 0.210 m). Gaemi alone 15 mm/h,
  2025-07-06 alone 40 mm/h: the constant sink fails the stationarity check.
- Validation (2026-12-30, PR 33): q_s fixed at 15 mm/h, six events. **Fails**: 0/3 flood events
  and 0/3 no-flood events pass. The model floods 8 to 11 sensors in each no-flood event. Even the
  calibration events have under half of their sensors within 0.10 m, so criterion P1 cannot pass
  with this model. No parameter changed after the runs.
- `projects/flood-sim/GLOSSARY.md` (2026-12-30, Archi): definitions of all terms in the step 3 results.
  Rule: every new result term goes into this file in the same PR.

- Learning design (2026-12-30): Archi learns system recognition, not typing code.
  `projects/flood-sim/ARCHITECTURE.md` gives the blocks, one event run step by step, the decision
  tables and the error history. `tools/import_graph.py` generates its module graph; gate A warns
  when the graph is stale. README has a "Claims and evidence" table. `docs/workflow.md` has the
  learning loop (answer first, explain back, predict, find a planted error). PR template has a
  design note. `docs/FINDINGS.md` has a "Check status" table.

## Next steps

- archmap: after the quiz, fix the view that did not answer a question. If it passes, add `gateway/`
  as the second target, generate `ARCHITECTURE.md` from `archmap.json` (now the two copies can
  differ), and add the build check to the gate.
- flood-sim: the first docstring line of `swe2d.py` says "first-order". The default is order 2.
- flood-sim: `event.py` holds site model, run control (it calls the solver) and observation operator.
  Consider a split.

0. Flood simulator: Archi confirms or changes the pass criteria in `CALVAL_PLAN.md`. Then add the
   outfall backwater rule (step 6 below), calibrate again on Gaemi and 2025-07-06, and validate on
   the same six events with a new plan file written before the runs.

1. Run the FD part only, as a quick check: `cd projects/pinn-cavity && python fd_solver.py 33 100`.
2. Ask Archi before you start the full `run_all.sh`. It takes about 1.5 hours.
3. Add `lbfgs_iters` to the run JSON in `pinn.py`.
4. Start a seed study for the PINN runs. Each setting has one seed only.
5. Flood simulator step 3: get the Kaohsiung tide series (CWA CODIS) and the Love River stage
   (Kaohsiung City Water Resources Bureau) for July 2024. Then replace the constant sea level.
6. Flood simulator step 3: add an outfall backwater rule to the sink (no sink when the river
   level is above the outfall). The river stage is not available, so use the model river level.
   Decide what to do with the 12 "none" carve cells (see the osmcarve run).
   Optional: run EA Test 2 at 5 m to confirm the point 5 grid trend.
7. Later: set up Docker for OpenFOAM and SU2 work.

8. Gateway: Archi adds `gate-full-run-clear` to the ruleset required checks.
9. Gateway: read the first full run on the GitHub runner. Set the regression tolerance from its noise floor.
10. Gateway: add golden entries for flood-sim step 3 after PR 8 merges.
11. Add gate C markers to the flood-sim README.

12. Flood simulator: rename the Gaemi comparison to calibration in the README (FINDINGS F1).
13. Flood simulator: decide how many events to use for calibration and for validation.

14. Learning loop: Archi reads `projects/flood-sim/ARCHITECTURE.md`, then explains it back.
    Then the first predict questions and the first planted-error branch.
15. pinn-cavity has no `ARCHITECTURE.md` yet.

## Open questions

- Calibration and validation events: Archi decides from the event inventory proposal.
  Does the sink rate fitted on 2025-07-06 match 20 mm/h? If not, the sink needs a backwater rule first.
- Generalisation roadmap: Archi decides the order (refactor before calibration is proposed),
  the config format (JSON, an exception to the "no config systems" rule), the calibration
  parameters (sewer sink as a fraction alpha of the design capacity), the pass criteria and
  the second site.

- Why did the Kaohsiung sewers remove only about 20 mm/h during Gaemi, against 45.7-64.5 mm/h
  from the design rule? Needs the river stage at the outfalls and the pumping-station records.
- What are the two low areas (45 and 10 cells, about lon 120.285, lat 22.647) that the carve
  joins to the river? A detention pond would connect through a pipe; a pit would not.

- Do the committed numbers reproduce after a full `run_all.sh`? Not verified yet.
- How many seeds are necessary to show a real difference between the PINN settings?
- Which Docker images to use for OpenFOAM and SU2? Not decided.
- Flood simulator: tide level at the Love River outlet in July 2024? Not confirmed. NCDR gives
  a 136 cm peak at the Kaohsiung tide station, datum not stated. The runs use 0.6 m and 1.36 m.
- Flood simulator: are the 1.44 m (FL0002) and 1.36 m (FL0003) sensor peaks real or sensor
  saturation? Not checked.
- Flood simulator: the Love River channel depth below the LiDAR water surface is not in the DTM.
  `condition_bed(depth=...)` can lower it, but no survey value is known.
- Flood simulator: how long can a planner wait for one result? This decides how much speed-up is necessary.
- Flood simulator: is the 0.5% rain-film error the kinematic-wave reference itself? A full SWE reference would confirm it.
- Flood simulator: why does ANUGA (DE0) keep the rain film at rest for the first 600 s? Not explained.
- Flood simulator: the Ritter dry-front order falls to 0.41 with order 2 on fine grids. Cause not confirmed.
- Flood simulator: EA Test 2 point 5. Guess: numerical diffusion of the thin film on coarse
  grids (cells next to dry cells use order 1). Test: a 5 m run, or order 2 next to dry cells.
- Flood simulator: should H_DRY be relative to a length scale? It changes depths by up to
  7.8e-4 m at wet/dry fronts in Test 6A. Probably not important for planners.

## Key decisions

- 2026-12-30, Archi: the learning goal is system recognition (why each part exists, how parts
  connect, why each decision), not writing code. Claude writes the code. New topics: give the
  answer first, then Archi explains it back. Agents still do not merge.

- 2026-12-30, Archi: three coding principles are in `CLAUDE.md` (short and direct, rules before
  defensive code, split modules for readability). `CLAUDE.md` stays short and stable for the KV cache.
  Changing items (progress, known issues) go in `HANDOFF.md` only.
- 2026-12-30, Archi: every result term must have a clear definition. Flood-sim terms: `projects/flood-sim/GLOSSARY.md`.

- 2026-12-28, Archi: the flood simulator is the main focus. The repository code for other projects stays.
- 2026-12-28, Archi: gates A, B and C block a merge. The nightly full run (D) only warns.
- 2026-12-28, Archi: agents may add tests. A change to or deletion of an existing test needs Archi's approval.
- 2026-12-28, Archi: new test files need no review. CODEOWNERS lists each existing test file by name.
- 2026-12-28, Archi: a failed full run opens an issue and stops merges until it is fixed.
- 2026-12-28, Archi: the full run starts after a code change on main and once a week, not every night.
- 2026-12-28, Archi: golden entries are classed as invariant, benchmark or regression. Each has a reason.
- 2026-12-28, Archi: two solid rules are in `CLAUDE.md`. If Claude can do a task with a script, Claude uses a script. Write only relevant and necessary tests.
- 2026-12-28, Archi: agents do not merge pull requests. Archi reviews and merges every pull request.
  Reason: agents use Archi's account, so code owner review cannot work for agent PRs.

- This repository holds code, results and portfolio text only.
  Short learning notes go in `notes/`. Long lessons stay in the claude.ai project.
- Validate the classical solver first. Then use it to measure the ML model.
- Do not push to `main` directly. Work on a branch.
- Write repository text in English, ASD-STE100 style.
  Exception: `projects/pinn-cavity/README.md` stays in Traditional Chinese.
- Docker is for OpenFOAM and SU2 work later. It is not set up now.
- Flood simulator: own finite volume solver first, then a check against ANUGA.
  Add an FNO only if the validated solver is too slow. Archi approved the start (2026-12-23).
- Flood simulator: Numba is the default backend. NumPy stays as the reference and in the tests.
  Numba needs a uniform Manning n. A spatial n falls back to NumPy.
- Flood simulator units are SI, not nondimensional. Manning n and rain data are dimensional.
- Flood simulator default is order 2 (CFL 0.25). Order 1 stays as an option and in the tests.
  Reason: order 1 fails for thin rain-fed films when S dx / h > 1, which is normal on a 20 m grid.
- EA benchmark data: download with checksum to `projects/flood-sim/data/`. Do not commit it.
- Flood simulator step 3: Kaohsiung Sanmin / Love River box and Typhoon Gaemi (SITE_SELECTION.md).
  Sewers are a uniform loss rate ("sink"), not pipes. Box edges are "outflow". The sea level at
  the river mouth is a constant assumption until the tide series arrives.
- Flood simulator, first user: urban planners (decided by Archi, 2026-12-23).
  They compare scenarios, for example with and without a detention pond.
  So version 1 must show two scenarios side by side and a depth difference map.
  Emergency responders are the candidate user for version 2. Only they need fast answers, so an FNO waits until then.
- Gateway rule 4 (800 changed lines) is removed (Archi, 2026-12-29). Archi reviews every PR,
  so the limit only forced stacked PRs (one of them merged into a dead branch). Gates B and C
  stay. Gate A keeps the other hygiene rules and prints the line count. Archi also removes the
  code owner review from the ruleset: agent PRs use Archi's account, so it can only block.
- Flood simulator step 3 sewer design sink: T 5 yr, C 0.79, t_c 60 min are Claude's choices
  from the NLMA guide, not from the Kaohsiung plans. The 20 mm/h fit stays the main run;
  the design runs show the gap.
- 2026-12-29, Archi: `docs/FINDINGS.md` records each error that Archi finds in Claude's work
  (date, finding, error, root cause, correct method). Add entries at the end; do not edit old ones.
- 2026-12-30, Archi: `CLAUDE.md` has a new section "Workflow" (plan and pass condition first, prototype first,
  one verifiable step at a time, attack the premise, reviewer role, at most three threads).
  Roles and handoff format are in `docs/workflow.md`. Agent self-merge wording is removed everywhere.
