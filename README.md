# DK1 paper strategies, as P&L

The battery and the day-ahead-to-imbalance test, shown the way a desk would look at them: P&L per day and
cumulative, hit rate, € per MWh, worst day, max drawdown and Sharpe ratio, with the fees a small trader pays.
Paper trades only, 1 MW.

Dashboard: [jacobazu.github.io/dk1-pnl](https://jacobazu.github.io/dk1-pnl/)

![Cumulative P&L, backtest](results/cumulative.png)

Numbers in [results/metrics.csv](results/metrics.csv), days in [results/daily.csv](results/daily.csv).

- The battery climbs almost every day, so its Sharpe ratio is very high. That leaves out what the battery costs to
  build, which is what really decides if it pays.
- Day-ahead to imbalance goes up and down with long drawdowns, and the small trader's fees take a large part of it.

## Sizing and loss limit

Rules in [RULES.md](RULES.md), results in [results/variants.csv](results/variants.csv).

- Battery: neither helps. It almost never has a losing month, so the limit never stops it, and smaller sizes on
  unsure days give up money without making it steadier. It stays at 1 MW.
- Day-ahead to imbalance: the monthly loss limit roughly halves the worst drawdown and lifts the Sharpe ratio, at
  almost no cost per day. Sizing by how sure the forecast is can't be tested: the forecast's chances are only saved for live days.

## Strategies

- Battery, day-ahead only: 1 MW / 2 MWh, plan from the price forecast, from [dk1-battery-trade](https://github.com/jacobazu/dk1-battery-trade).
- Day-ahead to imbalance: 1 MW per quarter, from [dk1-imbalance-forecasting](https://github.com/jacobazu/dk1-imbalance-forecasting).

## Fees

- As in the repos: Nord Pool day-ahead 0.055 €/MWh, eSett imbalance 0.133 €/MWh, battery wear 20 €/MWh sold.
- Small trader: Nord Pool small participant 0.140 €/MWh and at least 3,000 € a year
  ([fee schedule 2026](https://www.nordpoolgroup.com/4a7ad8/globalassets/trading-and-services/nord-pool-fee-schedule-2026-nordic-and-baltic-market.pdf)),
  plus eSett's 30 € a week ([eSett, Oct 2026](https://www.esett.com/app/uploads/2026/08/Imbalance-Settlement-Agreement-Appendix-1-1.10.2026-31.10.2026.pdf)).
- Live battery days don't save MWh traded, so the small-trader fee there uses the backtest's MWh a day.
- Backfilled live days are kept but not counted.

## License

Code: [MIT](LICENSE). Not trading advice.
