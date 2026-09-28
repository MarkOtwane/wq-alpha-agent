# Submitted Alphas

> Copy this file to `submitted-alphas.md` before running the agent.
>
> Every backticked expression here is treated as a **correlation hazard**: the
> guard rejects candidates that overlap an existing row by 0.92 or more, and it
> counts how many rows share an inferred family. Keep it current — an alpha you
> submitted but did not record is invisible to the guard, and BRAIN will still
> measure your next candidate against it.
>
> If you are on a team, include teammates' submitted alphas too.

| # | Alpha Expression | Notes |
|---|-----------------|-------|
| 1 | `rank(-ts_sum(returns, 3)) * rank(volume / ts_mean(volume, 20))` | example row — replace with your own |
| 2 | `signed_power(rank((open - close) / close) * rank(ts_rank(volume, 120)), 0.3)` | example row — replace with your own |
