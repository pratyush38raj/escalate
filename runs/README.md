# runs/

One folder per official evaluation: `<UTC timestamp>_<commit>_<name>/`

- `config.json` — what was run
- `meta.json` — git commit, seed, versions, cost, duration, status
- `metrics.json` — results
- `steps.sqlite` — raw step log (git-ignored; attach to the GitHub Release)

Commit the summary files right after each run. Never edit them by hand.
