# Rules

Changes go in a new dated section below; this one is not edited.

## 4 Dec 2026: sizing and loss limit

### Variants, per strategy

- **Base**: 1 MW every day, as in the source repos.
- **Sized**: MW scaled by how sure the forecast is, between 0.25 and 1 MW.
- **Limit**: 1 MW, with a monthly loss limit.
- **Sized + limit**: both.

P&L per MWh fees and battery wear scale with the MW. Fixed fees (the small trader's yearly floor and eSett's weekly
fee) are paid in full whatever the size.

### Sizing

- **Battery, day-ahead only.** Width w_t = `planned` − `worst_5pct_ex_ante` for the day, from dk1-battery-trade
  `results/limit_daily.csv` (limit `none`): how far the worst 5% of the plan's own scenarios fall below what it
  expects. Known before the auction. m_t = median of w over the 60 days before. Size = m_t / w_t, kept between 0.25
  and 1. With fewer than 30 earlier days, size 1. A battery at size s is s MW / 2s MWh, so the day's P&L scales by s.
- **Day-ahead to imbalance.** For each quarter with a position, from `forecasts/da_imbalance_log.csv` (model `ens`):
  sureness c = 1 − H / ln 3, with H = −Σ p ln p over the down/none/up chances. m = median c over the positions of
  the 60 days before. Size = c / m, kept between 0.25 and 1. With fewer than 10 earlier days, size 1.
  Quarter P&L = 0.25 × size × (position × spread − |position| × 0.188), spread from `results/outcomes.csv`.
  These chances are saved only for live days (from 17 Oct 2026), so this one is a live test only.

### Loss limit

- For each strategy and calendar month: L = 3 × the median absolute daily P&L (base) over the 60 days before the
  month. With fewer than 30 earlier days, no limit that month.
- Once the month's P&L, after a day is settled, is below −L, the strategy trades nothing for the rest of that month.
  The day the limit is hit counts in full.

### Measures and verdict

- Per variant: mean € a day, total, hit rate, worst day, max drawdown, annualised Sharpe (mean / std × √365), for both
  fee cases.
- A variant is **better** than base if its Sharpe is higher **and** its max drawdown is lower, fees as in the repos.
- Also shown: mean daily difference against base, Newey-West p (7 lags), Holm over the variants of a strategy.
- Battery: judged on the backtest (18 Nov 2025 to 10 Oct 2026). Loss limit for imbalance: judged on its backtest
  (2 Nov 2025 to 10 Oct 2026). Imbalance sizing: judged on live days on **1 Mar 2027**, same verdict rule, with the
  number of days stated.
- Battery sizing live needs the battery repo to save its worst-5% number every day; until then it is backtest only.
- If no variant is better, the strategies stay at 1 MW with no limit and the README says so.

## Changed 4 Dec 2026: no live test

- Imbalance sizing is left out. Its down/none/up chances are saved only for live days, so it can't be checked on
  past data, and nothing is judged on a later date.
- Battery sizing is judged on the backtest only.

## 5 Dec 2026: strategy rules for day-ahead to imbalance

### Rules

Per quarter of day D, from the forecast saved before the auction (model `ens`): expected gap E (imbalance price minus
spot, €/MWh), fee f = 0.188 €/MWh. Quarter P&L = 0.25 × (MW × gap − |MW| × f), MW between −1 and 1.
"The 60 days before" are the days D−61 to D−2 with every quarter scored; with fewer than 30 such days a rule falls
back to **now**.

1. **Now**: 1 MW, long if E > f, short if E < −f, else nothing.
2. **Minimum edge**: as now, but only quarters with |E| ≥ k. k is the one of 0, 1, 2, 5, 10, 20 €/MWh with the
   highest P&L over the 60 days before (ties: the smaller k).
3. **Size by edge**: direction as now, MW = |E| / m, at most 1, m = median |E| over the quarters of the 60 days before.
4. **Volatility target**: direction as now, MW = s̄ / s, at most 1. s = standard deviation of the gap over every DK1
   quarter from 09:00 on D−8 to 09:00 on D−1 (Danish time, Energi Data Service). s̄ = median of s over the 60 days
   before D (each with its own window). Fewer than 30 earlier values of s: 1 MW.
5. **Risk-aware**: long, short or nothing, whichever has the lowest average loss over its worst share 1 − a of the
   forecast mixture (CVaR): long costs f − (mean of the lowest 1 − a of the gap), short f + (mean of the highest
   1 − a), nothing 0. a is the one of 0, 0.1, 0.25, 0.5 with the highest P&L over the 60 days before (a = 0 is now).
   Tails from `results/da_imbalance_quarters.csv` (backtest), `forecasts/da_imbalance_tails_log.csv` (live) and
   `results/da_imbalance_tails_backfill.csv` (live days before that log, worked out afterwards), all in
   dk1-imbalance-forecasting.

Each rule also with the **monthly loss limit** of the 4 Dec section, on its own P&L, counting only days settled
when the position is taken: no trades on D once the month's P&L up to D−2 is below −L. 5 rules × 2 = 10 tries.

References, not tried: the benchmark forecast with rule 1, always long, always short.

### Days

- Backtest: the days in `results/da_imbalance_quarters.csv` (2 Nov 2025 to 10 Oct 2026). Every rule is measured from
  the 61st day, so all have their 60 days before.
- Live: days scored in dk1-imbalance-forecasting. Rule positions are saved in `results/strategies_positions_log.csv`
  for each delivery day from 7 Dec 2026, before the day starts, and never changed. Earlier live days are worked out
  afterwards and starred.

### Measures and verdict

- Per rule and limit: mean € a day, total, hit rate, worst day, max drawdown, average of the worst 1 in 40 days,
  yearly Sharpe, probabilistic Sharpe, and deflated Sharpe for 10 tries (Bailey and López de Prado 2014), fees as
  in the repos.
- A rule is **better** than now if, on the backtest, its Sharpe is higher **and** its max drawdown is lower. Live is
  shown, not judged.
