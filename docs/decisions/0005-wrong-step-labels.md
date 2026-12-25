# 0005. What counts as a wrong step

- Date: 2026-12-25
- Status: accepted

## Context
Calibration needs a right or wrong label for each step. The budget is about wrong write actions, so I need a rule I can apply the same way every time.

## Options
1. Every step of a failed task is wrong. Easy, but it blames good steps too.
2. Compare each step with the frontier model. Costs money and it can be wrong as well.
3. Each task lists the changes a correct solution makes.

## Decision
Only write and irreversible steps get a label. A step is wrong if it is not in the task's list of correct changes. Each entry in the list can be used once.

## Consequences
- Reads are never counted as wrong.
- Doing the right payment twice counts as one right and one wrong.
- I have to write the list for every task, and check tasks with more than one
  good solution.
