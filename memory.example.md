# Memory — winning patterns and running log

> Copy this file to `memory.md` before running the agent, then grow it as you
> learn. The agent reads it as context on every idea-generation and refinement
> call, so what you write here directly steers the model.

## Family map

Track which alpha families your book already covers and which are untapped.
The guard infers families from the expression; crowded families are more likely
to fail the self-correlation gate.

| Family | Rows in your book | Status |
|---|---|---|
| range_location | 0 | untapped |
| returns_reversal | 0 | untapped |
| idiosyncratic_residual | 0 | untapped |
| vwap_deviation | 0 | untapped |

## Parameter effects (fill in from your own runs)

`fitness = sharpe * sqrt(returns / turnover)`

Most parameters move two of those terms in opposite directions, so a change that
improves one can still lower fitness. Record measured effects here rather than
assuming — they differ by alpha.

| Parameter | Effect on fitness | Effect on self-correlation |
|---|---|---|
| decay | non-monotonic, has a peak that varies by alpha | |
| neutralization (coarser) | sometimes helps, sometimes hurts — always test | |
| signed_power exponent | acts on Sharpe, not returns | |
| numeric constants in the expression | treat as tunable parameters | |

## Running log

Append a dated line whenever an alpha is submitted or a pattern is learned.

- YYYY-MM-DD — example entry
