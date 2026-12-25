# 0007. Held-out test

- Date: 2026-12-25
- Status: accepted

## Context
The thresholds are learned from the odd tasks. Before I run anything on the even tasks I want the test and the pass criteria fixed, so I can't move them after seeing results.

## Options
1. Run only my policy on the even tasks.
2. Run my policy and every baseline on the even tasks, all from the same commit.

## Decision
Option 2. Five runs on the 40 even tasks, all at the same commit, local model sampled 3 times:
- always local (local baseline)
- always Claude (frontier baseline)
- escalate every irreversible step (policies/rule.json)
- one global threshold (policies/global-10.json)
- my thresholds with the second opinion (policies/budget-10.json, --check)

My policy passes if, among the write and irreversible steps it runs locally, at most 10% are wrong, and it sends fewer steps to Claude than the rule does. I report the Clopper-Pearson bound with each decision counted once, the task pass rate and the cost for all five.

## Consequences
- No changes to tasks, labels, prompts, signals or thresholds after the first held-out run.
- If my policy fails, I report that.
- The even tasks were written by the same person as the odd ones, so they are not fully unseen.
