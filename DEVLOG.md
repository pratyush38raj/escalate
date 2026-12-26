# Dev log

Three lines per milestone: **done / broke or learned / next**. Newest at the top.

## Held-out test
- Done: froze everything and ran all five policies on the 40 even tasks. Mine passed: 1 wrong out of 51 local writes and sends (bound 9.0%), and it called Claude 29 times against 59 for the simple rule. About a fifth of the cost of just using Claude
- Learned: one bad payment still slipped through on 020. The amount came from a file and the checker never sees files. The plain rule was safer and passed 2 more tasks. Ollama hung once during the global run, so I threw that run away and did it again
- Next: write it up

## Second opinion
- Done: the local model now double checks every send, payment and delete, looking only at my request. Emails also need a real address now. Added tasks 041 to 080
- Learned: sampling can't catch a mistake the model makes every single time. The check caught 10 of 14 bad steps, but it also flags about a third of the good ones
- Next: freeze it all and try it on the even tasks

## Thresholds and escalation
- Done: a threshold per risk class, a replay script so I don't have to rerun everything, and risky steps actually go to Claude now. Budget is 10% (ADR 0006)
- Learned: I was counting the same step from every run as new data, which made the bound look way better than it is. Counted once, only writes could stay local
- Next: find a signal that catches what sampling misses

## Calibration data
- Done: 40 tasks, 438 calibration steps
- Learned: a score of 1.0 was still wrong 5 of 57 times on irreversible steps. Task 033 was unclear about the payee, so leave it out of run 20261225-130502
- Next: set the thresholds

## Confidence signals
- Done: agreement, sampling, request check, step labels
- Learned: agreement alone misses some wrong actions
- Next: collect calibration data

## Baselines
- Done: claude 20/20, local 17/20
- Learned: the local model once followed an instruction hidden in a file
- Next: confidence signals

## Setup
- Done: got the starter code on git
- Learned: -
- Next: get ollama running, see what my laptop can handle
