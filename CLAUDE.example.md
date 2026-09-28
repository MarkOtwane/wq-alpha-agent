# CLAUDE.md — WQ-Alphathon Project Instructions

> Last updated: 2026-06-03
> These instructions apply to every alpha-generation and alpha-refinement task in this folder. They OVERRIDE skill defaults where they conflict.
> **This is a template.** Copy it to `CLAUDE.md` and adapt it to your own
> book. It is read as context on every model call, so it is the main lever
> you have over what the agent proposes. Specific alpha expressions have
> been removed; the strategy behind them has not.


---

## 1. Project Context

This project is the user's submission pipeline for the **WorldQuant BRAIN International Quant Championship (Alphathon)**. The primary goal is to generate and refine alphas that:

1. Pass all **7 IS gates** on the BRAIN platform (see Section 2).
2. Pass the **8th gate**: correlation < 0.7 against every alpha in `submitted-alphas.md`.
3. Achieve a high **OS (Out-of-Sample) score**, not just IS pass — see Section 4.

The user is on a team; submitted-alphas.md may include teammate alphas. Treat every entry there as a correlation hazard.

---

## 2. The 8 Mandatory Submission Gates

| # | Requirement | Must Be |
|---|---|---|
| 1 | Turnover | > 1% |
| 2 | Turnover | < 70% |
| 3 | Weight distribution | Well distributed |
| 4 | Competition eligibility | Matches at least one competition |
| 5 | Sharpe | ≥ 1.25 |
| 6 | Fitness | ≥ 1.0 |
| 7 | Sub-universe Sharpe | ≥ 0.01 |
| 8 | Self-correlation (vs submitted-alphas.md) | < 0.7 |

An alpha that fails ANY of these is not submittable. Plan for all eight from the start — do not treat correlation as an afterthought.

---

## 3. Companion Files (always read first)

When invoking either `alpha-idea-generator` or `alpha-refiner` skills, read these in this order before composing anything:

1. **`CLAUDE.md`** (this file) — strategy, defaults, gates
2. **`memory.md`** — winning-alpha patterns, family map, OS diagnostic table, running log
3. **`submitted-alphas.md`** — every existing alpha (treat as correlation hazards)
4. **`wq-brain-operators.md`** — only operators that exist on BRAIN

Never invent operators. If unsure, fall back to one verified in `wq-brain-operators.md`.

---

## 4. MANDATORY OS-SCORE STRATEGY

The IS gates are necessary but not sufficient. The competition ranks on **OS performance**, not IS. An alpha that scrapes through IS but overfits will rank poorly OS. The following rules are EXTRACTED FROM ANALYSIS OF OUR OWN WINNING ALPHAS (#10 GOOD, #11 EXCELLENT, #12 8-PASS) and are non-negotiable starting points.

### 4.1 The Three Structural Levers (Proven by the Winners)

These are the patterns that separate the user's GOOD/EXCELLENT alphas from the ten that failed.

**Lever 1 — Tail compression via `signed_power` (single biggest factor)**

Eight of twelve submitted alphas had no tail compression and only one of those (the EXCELLENT one) succeeded by other means. Tail compression is essentially free upside.

- Default: wrap the final expression in `signed_power(<expr>, 0.3)`.
- For more aggressive concentration-killing (use when raw signal has heavy tails): `signed_power(<expr>, 0.0001)` — preserves sign and ordering while flattening magnitudes to near-constant.
- Mid-range: `signed_power(<expr>, 0.5)`.
- **Controlled experiment evidence:** Two alphas in the book share the same two-term price × volume skeleton. One was rejected outright. The other — identical idea, but wrapped in `signed_power(..., 0.3)` and using a 120-day volume baseline instead of a 20-day one — graded GOOD. Same signal, two structural changes, opposite outcomes.

**Lever 2 — Long normalization windows (60–120 days)**

- For the **baseline / normalization** component (the thing the signal is compared against — `ts_mean`, `ts_std_dev`, `ts_zscore`, `ts_rank`): use **60–120 days**. Reserve short windows (≤20d) ONLY for the fast signal component.
- Short baselines (8–30d) overfit to recent IS regime; they tune to whatever volume/price regime dominated 2018–2022 and generalize poorly OS.
- Winning windows in the book: 120d (Alpha #10), 80d (Alpha #11), 90d (Alpha #8).

**Lever 3 — Don't mix time horizons inside one expression**

- Fast × fast: OK
- Slow × slow: OK
- Fast × slow: USUALLY FAILS (a rejected alpha in the book multiplied a quarterly fundamental ratio by an intraday price move — the horizons fight each other)
- If the alpha needs both horizons, separate them: use `group_neutralize` to remove the slow trend, then apply the fast signal on the residual.

### 4.2 OS-Biased Default Settings

Use these as the starting point in EVERY new alpha unless the family explicitly requires deviation:

| Setting | OS-biased default | Why |
|---|---|---|
| Region | USA | |
| Universe | **TOP2000** (not TOP3000) | Removes noisiest 1000 stocks → more stable year-by-year Sharpe |
| Delay | **1** | Delay 0 invites look-ahead bias that IS tolerates but OS punishes |
| Decay | **10–15** (not 5) | Higher decay smooths turnover, generalizes better OS |
| Neutralization | **Sector or Subindustry** | Removes market-direction exposure → stable across regimes |
| Truncation | **0.05** (not 0.08) | Smooths concentration risk across years |
| Pasteurization | On | |
| NaN Handling | On (or as the data requires) | |
| Target turnover | **20–50%** | Sweet spot for OS; <5% or >70% always hurts OS |

Justify any deviation from these defaults in one sentence in the output file.

### 4.3 Overfitting Guards

- **Iteration limit:** If you have refined the same alpha 4+ times on IS results, the signal is probably curve-fitted to IS. Simplify the expression OR change family. Do not keep tuning.
- **Simplicity rule:** A clean 2-operator expression generalizes better OS than a 5-operator one. If the expression has more than ~4 operator layers, ask whether each is earning its place.
- **Lookback discipline:** Never shorten a window below 20 days "to see if it fixes IS Sharpe" — that's the canonical overfitting move.

### 4.4 Regime Stability Check

Before declaring an alpha ready, scan the per-year IS breakdown:

- If 2019 (steady bull) is weak → mean-reversion is fighting the trend → wrap signal in `group_neutralize(..., sector)` to isolate within-sector reversals.
- If 2022 (drawdown) is weak → signal is long-bias → add neutralization or invert sign where appropriate.
- If **2+ years** are consistently weak (Sharpe < 0.5) → the signal family is wrong, not the settings. Change family.

### 4.5 Look for Novel Price Constructions

The strongest alpha in the book is built on a **range-location construction** — a classic technical indicator measuring where the close lands inside the day's high–low range. Most books end up over-indexed on `rank(returns) × rank(volume)` variants. Underexplored constructions to prioritize:

- Chaikin Money Flow variants and accumulation/distribution
- Bollinger band position
- Garman-Klass / Parkinson / Rogers-Satchell volatility estimators
- Intraday vs. overnight return decomposition
- Idiosyncratic volatility (Ang-Hodrick-Xing-Zhang)
- MAX effect (Bali-Cakici-Whitelaw)
- Accruals (Sloan)
- Cross-sectional dispersion / cross-firm dispersion

See `memory.md` for the full family map and which are still untapped.

---

## 5. Skill Workflow Overrides

The two skills (`alpha-idea-generator`, `alpha-refiner`) already define their own workflows. These additions take precedence:

### For `alpha-idea-generator`:

**Insert as Step 0 (before reading submitted-alphas.md):** Read `CLAUDE.md` and `memory.md` to load the OS strategy and family map.

**Override Step 5 (Compose the expression):** Default-wrap the final expression in `signed_power(..., 0.3)` unless the family explicitly requires bare output. Use 60–120 day baselines. Apply the "don't mix horizons" rule.

**Override Step 6 (Settings):** Use the Section 4.2 OS-biased defaults, not the original skill table.

**Override Step 7 (Backup variants):** B1 should always be "tighter compression" (`signed_power(..., 0.0001)` if the primary was 0.3); B2 should be "longer window" (push baseline from 60d to 120d); B3 should be a family-adjacent novel-construction variant from Section 4.5.

**Output addition:** Add an "OS risk note" subsection to the saved markdown that lists which OS failure modes this alpha is most exposed to (overfitting, regime sensitivity, turnover instability) and which backup addresses each.

### For `alpha-refiner`:

**Insert as Step 0:** Read `CLAUDE.md` and `memory.md` before reading submitted-alphas.md.

**Override Step 1 Diagnose — add OS column to the diagnostic table:**

| IS Symptom | OS Failure Mode | OS Fix |
|---|---|---|
| IS Sharpe ≫ OS Sharpe (when known) | Overfit to IS regime | Longer baseline (60–120d), simpler expression, ≤4 operators |
| OS Fitness drops vs IS | Regime sensitivity | `group_neutralize(..., sector)`, TOP2000 |
| Self-correlation > 0.7 | Family overlap | New family entirely — see Section 4.5 |
| OS Turnover spikes | Signal too reactive | Increase Decay (+2 increments) |
| One year (2019 or 2022) weak | Regime dependency | Sector neutralization or signal inversion |

**Override Step 3 Refinement priority — insert at top of priority order:**

0. **OS-strategy pre-flight check** — does the expression already use `signed_power` tail compression and a 60–120d baseline? If not, those are the first edits BEFORE touching anything else.

**Override Step 4 Track Best — add OS criterion:** The "best variant" is the one with highest IS fitness AND the most OS-friendly structure (tail-compressed, long baseline, sector-neutralized). A slightly lower-IS-fitness variant that scores higher on OS structure wins.

---

## 6. Hard Rules (never violate)

- Never use an operator not in `wq-brain-operators.md`. If unsure, swap it.
- Never propose an alpha without reading `submitted-alphas.md` first.
- Never omit settings — the full setting block (Region, Universe, Delay, Decay, Neutralization, Truncation, Pasteurization, NaN Handling) is part of the alpha.
- Never re-tune the same alpha more than 4 iterations on IS — switch family instead.
- Never use Delay 0 unless the user has explicitly asked AND the data is end-of-day-safe.

---

## 7. File Hygiene

- Output alphas use the global naming convention: `YYYY-MM-DD-alpha-idea-NN.md` or `YYYY-MM-DD-alpha-refine-NN.md`.
- Update `submitted-alphas.md` only when the user confirms an alpha has been submitted to BRAIN. Show the proposed addition first and wait for confirmation.
- Update `memory.md` (Running Log section) whenever a new alpha is submitted or a new pattern is learned. Show the diff first and wait for confirmation.
- Never overwrite `submitted-alphas.md` or `wq-brain-operators.md` without explicit user approval and a visible diff.
