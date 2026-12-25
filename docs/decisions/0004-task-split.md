# 0004. Split tasks into calibration and held-out

- Date: 2026-12-25
- Status: accepted

## Context
The thresholds need data to learn from and separate data to test on. I want the split fixed before I collect any confidence scores.

## Options
1. Split by step. Steps from the same task would end up on both sides.
2. Split by task number: odd for calibration, even for held-out.
3. Random split by task with a saved seed.

## Decision
Odd task numbers are for calibration and even ones are held out. New tasks follo the same rule.

## Consequences
- looked at tasks, so the held out ones there are not completely unseen.
- Steps inside one task are related, so the Clopper-Pearson bound will look tighter than it really is. I need to say this in the write-up.
