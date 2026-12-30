# Findings: errors that Archi found in Claude's work

This file records each error that Archi found in the work of Claude.
It is not the same as the README sections "Errors that I found in my own output".
Those sections list the errors that Claude found itself.

Each entry has five parts:

- **Date**
- **What Archi found**
- **What Claude did wrong**
- **Root cause**
- **Correct method**

Add new entries at the end. Do not change old entries. If a later entry corrects an
old one, say so in the new entry. The table "Check status" at the end is the exception:
it records which check now catches each finding.

---

## F1. Calibration reported as validation (Typhoon Gaemi, flood-sim step 3)

**Date:** 2026-12-29

**What Archi found**

The sewer sink rate of 20 mm/h makes the model agree with the Gaemi flood sensors.
Claude chose this rate from the same sensors. Then Claude reported the agreement as a
validation result. Archi asked: "We tuned the value to get the result, and now you assume
that this is correct and look for the cause?" Archi also asked why calibration and
validation are both necessary.

**What Claude did wrong**

1. **Calibration called validation.** The 20 mm/h rate comes from the rain rate at which
   the 14 flooded sensors start to read water. Claude then compared the model with the same
   sensors. The README set-up table labels these sensors "Validation"
   (`projects/flood-sim/README.md`, section "Model set-up"). The README section
   "What the model gets right" presents the fitted agreement as a model result.
   An agreement with the data that set the parameter is necessary, not evidence.
   The README did state that 20 mm/h is a fit (item 4 of "What the comparison shows").
   But the labels and the summary still read as validation.
2. **Post-hoc explanation of a fitted value.** The design rule gives 45.7 to 64.5 mm/h.
   The fit is about one third of that. Claude then proposed a sensitivity study to find a
   physical cause for the low value (backwater at the outfalls). This treats the fitted
   value as correct and looks for a reason to keep it. The 20 mm/h can also compensate for
   other errors: the constant sea level, the DTM channel bed, the rain interpolation, the
   uniform sink and the 20 m grid. These errors can cancel in Gaemi and not in another event.
3. **Verification called validation.** After the sink fix (no sink in the river channel),
   the metrics changed by 0.00 to 0.02 m. This compares the code before and after a fix.
   It is verification (does the code solve the model correctly). It is not validation
   (does the model match the real world).

**Root cause**

- Claude did not split the data into a calibration set and a validation set before the
  first run. So every comparison used data that had already set a parameter.
- Claude wanted a positive result and read a fitted agreement as a confirmation.
- Claude used the words "validation" and "verification" loosely.

**Correct method**

1. Before a run, write which parameters are free and which data set each one.
   Data that sets a parameter is calibration data. It cannot validate the model.
2. Validate with data that the calibration did not use, and keep all parameters fixed.
   The best test is an independent event. A spatial split of the sensors in one event is
   weaker: the rain, the tide and the sewer state are the same for both groups.
3. The validation must be able to fail. Write the pass criterion (for example, a peak bias
   and a CSI limit) before the run.
4. When a fitted value differs from an independent value (here the design rule), report
   the gap as an open question. Do not search for a cause that keeps the fitted value.
   First list the other errors that the fit can absorb, and test them one at a time.
5. Use the words correctly. Verification: the code solves the equations correctly
   (gates 1 and 2). Calibration: parameters set from observations. Validation: a model
   with fixed parameters against independent observations.

**Actions in the repository**

- Rename the Gaemi comparison to calibration in the flood-sim README. State that 20 mm/h
  is a calibrated value. Not done in this entry.
- Decide how many events to use for calibration and for validation. Not done in this entry.

---

## Check status

A finding is closed when a check catches it, not when a rule describes it.
This table is the only part of this file that changes. Update a row when a check changes.

| Finding | Check now | Automatic? |
|---|---|---|
| F1 | `CALVAL_PLAN.md` fixes the free parameter, the events and the pass criteria before the runs (git history shows the order). The flood-sim README table "Claims and evidence" names the type of each claim. | No. A script cannot yet tell which data set a parameter. Candidate: each results JSON lists its calibration events, and a check fails when a validation JSON uses one of them. |
