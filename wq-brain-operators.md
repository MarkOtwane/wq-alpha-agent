# WorldQuant BRAIN — Verified Operators
> Source: https://platform.worldquantbrain.com/learn/operators
> Scraped: 2026-06-02

**Only operators listed here are confirmed to exist on BRAIN. Do not use any operator not on this list.**

---

## Arithmetic

| Operator | Level | Description |
|---|---|---|
| `abs(x)` | base | Absolute value |
| `add(x, y, filter=false)` / `x + y` | base | Element-wise addition. `filter=true` treats NaNs as 0. |
| `densify(x)` | base | Compresses grouping field into fewer available buckets |
| `divide(x, y)` / `x / y` | base | x / y |
| `inverse(x)` | base | 1 / x |
| `log(x)` | base | Natural logarithm |
| `max(x, y, ..)` | base | Element-wise maximum across ≥2 inputs |
| `min(x, y, ..)` | base | Element-wise minimum across ≥2 inputs |
| `multiply(x, y, ..., filter=false)` / `x * y` | base | Element-wise multiplication |
| `power(x, y)` | base | x ^ y |
| `reverse(x)` | base | -x |
| `sign(x)` | base | +1 / -1 / 0 (NaN if input is NaN) |
| `signed_power(x, y)` | base | sign(x) * abs(x)^y — preserves direction, flattens tails for y<1 |
| `sqrt(x)` | base | Non-negative square root. For signed: use `signed_power(x, 0.5)` |
| `subtract(x, y, filter=false)` / `x - y` | base | Subtraction, left to right |

---

## Logical

| Operator | Level | Description |
|---|---|---|
| `and(input1, input2)` | base | 1 if both true, else 0 |
| `if_else(input1, input2, input3)` | base | Ternary: if cond true return input2, else input3 |
| `input1 < input2` | base | 1 if true, else 0 |
| `input1 <= input2` | base | 1 if true, else 0 |
| `input1 == input2` | base | 1 if true, else 0 |
| `input1 > input2` | base | 1 if true, else 0 |
| `input1 >= input2` | base | 1 if true, else 0 |
| `input1 != input2` | base | 1 if different, else 0 |
| `is_nan(input)` | base | 1 if NaN, else 0 |
| `not(x)` | base | Logical negation |
| `or(input1, input2)` | base | 1 if either is true |

---

## Time Series

| Operator | Level | Description |
|---|---|---|
| `days_from_last_change(x)` | base | Days since x last changed |
| `hump(x, hump=0.01)` | base | Limits changes in input to reduce turnover |
| `kth_element(x, d, k, ignore="NaN")` | base | K-th value looking back d days |
| `last_diff_value(x, d)` | base | Most recent value of x in past d days that differs from current |
| `ts_arg_max(x, d)` | base | **Days since** the max occurred in last d days. Returns 0 if today is max. ⚠️ NOT the max value itself |
| `ts_arg_min(x, d)` | base | **Days since** the min occurred in last d days |
| `ts_av_diff(x, d)` | base | x – ts_mean(x, d), ignoring NaNs |
| `ts_backfill(x, lookback=d, k=1)` | base | Replace NaNs with most recent valid value in window |
| `ts_corr(x, y, d)` | base | Pearson correlation over past d days |
| `ts_count_nans(x, d)` | base | Count of NaN values in past d days |
| `ts_covariance(y, x, d)` | base | Covariance over past d days |
| `ts_decay_linear(x, d, dense=false)` | base | Linear-weighted decay over d days |
| `ts_delay(x, d)` | base | Value d days ago |
| `ts_delta(x, d)` | base | x − ts_delay(x, d) |
| `ts_mean(x, d)` | base | Simple mean over past d days |
| `ts_product(x, d)` | base | Product of values over past d days |
| `ts_quantile(x, d, driver="gaussian")` | base | ts_rank mapped through inverse CDF |
| `ts_rank(x, d, constant=0)` | base | Percentile rank of current value within past d days |
| `ts_regression(y, x, d, lag=0, rettype=0)` | base | Regression; rettype: 0=residual, 1=slope, 2=intercept, 3=y-pred, 4=SSE |
| `ts_scale(x, d, constant=0)` | base | Scales to 0–1 range over d days |
| `ts_std_dev(x, d)` | base | Standard deviation over past d days |
| `ts_step(1)` | base | Day counter, increments by 1 each day |
| `ts_sum(x, d)` | base | Sum over past d days |
| `ts_zscore(x, d)` | base | Z-score: (x − mean) / std over d days |

### ⚠️ Operators that do NOT exist on BRAIN (common mistakes)
- ❌ `ts_max(x, d)` — **does not exist**. Use `ts_rank`, `ts_arg_max`, or compose via other operators.
- ❌ `ts_min(x, d)` — **does not exist**. Use `ts_arg_min`.
- ❌ `ts_skewness(x, d)` — **does not exist**.
- ❌ `ts_kurtosis(x, d)` — **does not exist**.
- ❌ `ts_median(x, d)` — **does not exist**.
- ❌ `ts_ir(x, d)` — **does not exist**.
- ❌ `ts_partial_corr(x, y, z, d)` — **does not exist**.
- ❌ `ts_co_skewness(x, y, d)` — **does not exist**.
- ❌ `ts_co_kurtosis(x, y, d)` — **does not exist**.
- ❌ `ts_returns(x, d)` — **does not exist**. Use `ts_delta(x,1)/ts_delay(x,1)` or `returns` field.
- ❌ `ts_decay_exp_window(x, d, factor)` — **does not exist**. Use `ts_decay_linear`.

---

## Cross-Sectional

| Operator | Level | Description |
|---|---|---|
| `normalize(x, useStd=false, limit=0.0)` | base | Subtract market mean; optionally divide by std |
| `quantile(x, driver="gaussian", sigma=1.0)` | base | Rank then apply distribution to reduce outliers |
| `rank(x, rate=2)` | base | Cross-sectional percentile rank 0.0–1.0 |
| `scale(x, scale=1, longscale=1, shortscale=1)` | base | Scale so sum of abs values = book size |
| `vector_neut(x, y)` | genius | Orthogonalize x against y |
| `winsorize(x, std=4)` | base | Clip to ±N standard deviations |
| `zscore(x)` | base | Cross-sectional z-score |

---

## Vector

| Operator | Level | Description |
|---|---|---|
| `vec_avg(x)` | base | Mean of all elements in a vector field |
| `vec_sum(x)` | base | Sum of all elements in a vector field |

---

## Transformational

| Operator | Level | Description |
|---|---|---|
| `bucket(rank(x), range="0,1,0.1", skipBoth=False, NaNGroup=False)` | base | Divide ranked values into custom buckets for group ops |
| `trade_when(x, y, z)` | base | Change alpha only when condition met; reduces turnover |

---

## Group

| Operator | Level | Description |
|---|---|---|
| `group_backfill(x, group, d, std=4.0)` | base | Fill NaNs using winsorized group mean |
| `group_mean(x, weight, group)` | base | Harmonic mean within group |
| `group_neutralize(x, group)` | base | Subtract group mean from each value |
| `group_rank(x, group)` | base | Rank within group, 0.0–1.0 |
| `group_scale(x, group)` | base | Normalize to 0–1 within group |
| `group_zscore(x, group)` | base | Z-score within group |

### ⚠️ Group operators that do NOT exist
- ❌ `group_normalize` — use `group_scale` or `group_zscore`
- ❌ `group_std_dev`, `group_count`, `group_median`, `group_min`, `group_max`, `group_sum`, `group_percentage`

---

## Common Data Fields (not operators, but valid inputs)

| Category | Fields |
|---|---|
| Price/Volume | `close`, `open`, `high`, `low`, `volume`, `vwap`, `cap`, `adv20` |
| Returns | `returns` (daily simple return) |
| Fundamentals | `sales`, `assets`, `equity`, `earnings`, `cashflow`, `debt`, `pe`, `pb`, `ebitda`, `revenue` |
| Group fields | `industry`, `subindustry`, `sector`, `country`, `exchange` |
