# Workflow: roles and handoffs

`CLAUDE.md` section "Workflow" gives the rules. This file gives the roles and the handoff format.
It can change more often than `CLAUDE.md`.

## Roles

| Role | Who | Job |
|---|---|---|
| Product owner and architect | Archi | Sets goals and pass conditions. Reads the design note, explains the change back, then merges. Does not write the code. |
| Coordinator | Project chat Claude | Splits the work, starts threads, tracks progress, collects the decisions for Archi. |
| Researcher | Opus thread | Physics derivation and method design. Writes the plan and the pass condition first. |
| Engineer | Sonnet thread | Writes code from an approved plan. Opens pull requests. |
| Data assistant | Haiku thread | Downloads data and cleans formats. |
| Reviewer | Opus thread | Tries to refute the researcher and the engineer with evidence. |
| Finder | Thread | Records errors in `docs/FINDINGS.md`. Each week, groups repeated errors and proposes improvements. |

Threads do not talk to each other directly. All handoffs go through the coordinator.

## Sequence

1. The researcher writes a plan.
2. The reviewer challenges the plan.
3. Archi approves the plan.
4. The engineer writes the code.
5. The reviewer checks the code and the results.
6. Archi merges the pull request.

## Plan format

Each plan has these parts. Archi approves them before the work starts.

- **Goal:** one paragraph.
- **Question:** one sentence.
- **Pass condition:** a number. Example: "more than half of the sensors are within 0.10 m".
- **If it fails:** the next action, decided before the result.
- **Why it is worth doing:** the goal it serves and the decision it can change.

## Handoff format

Each thread ends with a short report to the coordinator:

- **Result:** what the thread found or built, with links.
- **Checks:** what was checked, and against what.
- **Evidence type:** verification, calibration or validation, for each claim.
- **Not verified:** the parts that nobody checked.
- **Next:** the next step and who owns it.

## Weekly improvement (finder)

1. Read the threads of the week, `docs/FINDINGS.md` and the corrections from Archi.
2. Group each error that occurs two or more times into one error type.
3. For each type, propose one improvement in this order: a check (test, lint or script),
   then a `CLAUDE.md` rule, then a skill for a fixed procedure that repeats.
4. Open one pull request. The finder does not change rules itself. Archi decides.

## Learning loop (Archi)

Archi learns system recognition: why each part exists, what it connects to, and which decision
put it there. Archi does not learn by typing code. The loop has four steps, in this order.

1. **Answer first.** Claude gives the full structure: `projects/<name>/ARCHITECTURE.md` for a
   project, the design note for a pull request. Archi does not guess before this step.
2. **Explain back.** Archi explains a block or a decision in Archi's own words. Claude marks
   each gap. The `grill-me` skill runs this as one question at a time.
3. **Predict.** Claude asks "if X changes, what happens to Y?". Archi answers first. Then a
   script or a run gives the real answer.
4. **Find the error.** Claude puts one plausible error on a practice branch. The error comes
   from a real past error (`docs/FINDINGS.md`, README error lists). Archi finds it.
   A practice branch never merges.
