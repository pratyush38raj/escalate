# 0006. Risk budget

- Date: 2026-12-25
- Status: accepted

## Context
The router needs a budget before I look at the held-out tasks. Repeated runs give the same action many times, so counting every step makes the bound look tighter than it is.

## Options
1. 5% budget, every logged step counts.
2. 5% budget, each distinct action counts once.
3. 10% budget, each distinct action counts once.

## Decision
10% budget, with each distinct action counted once at its lowest score.

## Consequences
- With 40 distinct writes and no errors, writes can stay local. 5% would need about 60.
- Irreversible steps always escalate at this budget unless a better signal shows up.
- The guarantee only holds for tasks like mine. Every wrong action so far comes from a trap task, so the error rate depends on how many traps I wrote.
- I report the every-step numbers too, but decisions use the distinct count.
- Two actions that only differ in wording, like the body of an email, count as the same decision.
