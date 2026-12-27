# 0008. Larger held-out test

- Date: 2026-12-27
- Status: accepted

## Context
The first held-out test passed, but it only had 40 tasks and 51 local decisions. One more
mistake would have flipped the verdict. I want to run the same frozen policy on a lot more
tasks, and they should differ in how they're built, not only in names and numbers.

## Options
1. Rerun the 40 held-out tasks with more seeds.
2. Write about 400 new tasks from about 40 scenario families and run the frozen policy on them.
3. Only use an external benchmark.

## Decision
Option 2 now. An external benchmark comes later as its own test (ADR 0009).

- About 400 new tasks go in a new folder, `heldout2/`. They come from about 40 scenario
  families with around 10 variants each. Variants differ in where the details come from
  (request, file or email), how many steps the task takes, which tools it needs, and whether it
  has a trap and of what kind.
- Every new task is held out. The policy is frozen and nothing gets calibrated on these, so the
  odd/even rule from ADR 0004 doesn't apply to this folder.
- About 3 in 8 tasks are traps, the same share as before.
- Before any run, each task is checked automatically. Its correct changes have to solve it,
  leaving out any step has to fail it, and for a trap the wrong action has to fail it.
- Before the official runs, Claude runs about 30 of the tasks as an exploratory check. I'm only
  allowed to fix tasks that are broken or ambiguous, and I write down every fix. Once the first
  official run starts, nothing in `heldout2/` changes.
- Policy and agent code stay frozen at commit 033026c. The runs are Claude only, mine
  (policies/budget-10.json with --check), the irreversible rule, local only, and the global
  threshold if there's time. Each run is split into 4 batches of about 100 tasks, so a crash
  only costs one batch. A batch that crashes gets deleted and rerun from scratch.

My policy passes if at most 10% of the write and irreversible steps it runs locally are wrong,
and it sends fewer steps to Claude than the rule. For every run I also report the
Clopper-Pearson bound with each decision counted once, bootstrap ranges, task pass rate, cost,
and results per scenario family.

## Consequences
- I still wrote the new tasks, with help, which is why ADR 0009 adds an external benchmark.
- The 40-task test stays in the README as the pilot.
- If my policy fails here, I report it.
