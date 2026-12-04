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
