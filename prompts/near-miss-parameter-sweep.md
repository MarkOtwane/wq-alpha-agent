# Prompt — near-miss parameter sweep

Use this when an alpha is **1–2 gates from 8/8**, the failing gates are **close to
their cutoffs**, and expression refinement has **stopped improving**. In that
situation the expression is already right and the settings are wrong. Changing
the expression again throws away a working signal; sweeping parameters is what
closes the gap.

Paste everything below the line into the AI model, filling in the two blocks.

---

You are refining a WorldQuant BRAIN alpha that is close to passing all 8
submission gates. **Do not rewrite the expression.** The signal works. Your job is
to find the parameter change that closes the remaining gap.

## Current alpha

```
<EXPRESSION>
```

Settings: `<REGION>`, `<UNIVERSE>`, Delay `<DELAY>`, Neutralization
`<NEUTRALIZATION>`, Decay `<DECAY>`, Truncation `<TRUNCATION>`, Pasteurization
`<ON/OFF>`, NaN handling `<ON/OFF>`

## Results

| Gate | Value | Cutoff | Pass |
|---|---|---|---|
| Turnover | | > 1% | |
| Turnover | | < 70% | |
| Weight distribution | | well distributed | |
| Competition eligibility | | matches ≥ 1 | |
| Sharpe | | ≥ 1.25 | |
| Fitness | | ≥ 1.0 | |
| Sub-universe Sharpe | | ≥ 0.01 | |
| Self-correlation | | < 0.70 | |

Also give: returns, drawdown, and every parameter value already tried with its
result, so nothing is repeated.

## How the gates relate

`fitness = sharpe × sqrt(returns / turnover)`

This is the key relationship. Fitness rises with Sharpe, rises with returns, and
falls with turnover. Most parameter changes move two of these in **opposite**
directions, so a change that improves the ratio can still lower fitness if it
costs enough Sharpe. Always predict the effect on all three terms, not one.

## Parameter effects, measured on this book

Ranked by observed impact. These are real measurements, not theory.

| Parameter | Effect on fitness | Effect on self-correlation | Notes |
|---|---|---|---|
| **Neutralization** (Subindustry → Sector) | **Largest lever.** Raised returns 34% at flat turnover; fitness 0.92 → 1.10 | Raises it (0.6548 → 0.6861) | Coarser grouping neutralizes away less signal. Try this FIRST when fitness is the blocker. |
| **`signed_power` exponent** | Large. 0.0027 → 0.3 raised Sharpe 1.55 → 1.74, fitness 0.88 → 1.01 | Moves it | Acts on **Sharpe**, not returns. Very low exponents (< 0.01) flatten magnitudes and suppress risk-adjusted return. 0.3 is the tested default. |
| **Decay** | Moderate, and **non-monotonic — it has a peak.** Measured 0 → 0.41, 3 → 0.74, 6 → 0.88, 12 → 0.92, 20 → 0.88 | Lower decay lowers it | Lower decay raises Sharpe but raises turnover faster; higher decay cuts turnover but costs Sharpe. Sweep both directions to find the peak; do not assume one direction. |
| **Universe** (TOP2000 → TOP1000) | Negative here: fitness 0.92 → 0.82 | Lowers it (0.6548 → 0.6124) | A smaller universe is not automatically better. Useful when correlation is the blocker, not fitness. |
| **Truncation** | **None observed.** 0.05 and 0.08 gave byte-identical results | None | Inert when weights never reach the cap — likely whenever `signed_power` compression plus neutralization already spread the weights. Do not spend simulations here unless weight distribution is the failing gate. |
| **Delay** | Not tested | — | Never use Delay 0 unless explicitly authorised; it invites look-ahead bias that IS tolerates and OS punishes. |

## Rules

1. **One parameter change per simulation.** Combined changes make the effect
   unattributable. Two separate sweeps that each teach you something beat one
   that teaches you nothing.
2. **Pick the lever that targets the failing gate.** Fitness → neutralization,
   then exponent, then decay. Self-correlation → the confirmation leg or the
   grouping. Turnover → decay.
3. **Protect gates that already pass, especially self-correlation.** State the
   current margin before every change. A change that fixes fitness but pushes
   self-correlation over 0.70 is not progress.
4. **Sweep non-monotonic parameters in both directions.** Decay has a peak. If
   one direction hurts, the other may help — do not conclude from a single point.
5. **Stop when a parameter is exhausted.** If both directions from the current
   value make things worse, that parameter is at its optimum. Say so and move to
   the next lever rather than making smaller and smaller tweaks.
6. **Know when parameters cannot close the gap.** If every lever is exhausted and
   the gate still fails, the signal is not strong enough and the expression must
   change. Say this plainly rather than continuing to sweep.

## Output format

For each proposed change, give:

- **Parameter and new value** — one change only
- **Predicted effect** on Sharpe, returns, and turnover separately, then on the
  failing gate
- **Risk** to the gates that currently pass, naming the margin at stake
- **What the result will tell you** either way

Propose changes one at a time, ordered most-promising first. After each result,
update your model of the parameter before proposing the next.
