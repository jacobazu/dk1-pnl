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

## Risk

On the Risk tab, numbers in `results/risk_*.csv`.

- Battery: few losing days and small ones, so there is little risk to show.
- Day-ahead to imbalance: a few quarters with a big gap between the imbalance price and spot decide the result. The
  worst live day was bigger than anything in the backtest, and the backtest starts in November 2025, after the
  spikiest months of the new Nordic balancing market.

How:

- Bad days: the 1-in-20 and 1-in-100 day (value at risk) and the average of the worst 1 in 40 days (expected
  shortfall, the level [Basel](https://www.bis.org/committees/bcbs/basel-framework/81327/chapter.pdf) uses), from the
  days themselves.
- Checks on live days: days worse than the backtest's lines against how many there should be, lit by Basel's zones
  ([MAR32](https://www.bis.org/committees/bcbs/basel-framework/81326/chapter.pdf)), with Kupiec's test (1995). The
  size of the misses against the backtest's average of its worst 1 in 40 days, tested on 20,000 draws of backtest
  days (Acerbi and Székely, 2014).
- How often a day loses this much: a generalised Pareto curve on the worst 10% of backtest days, as is common for
  spiky power prices ([Chan and Gray, 2006](https://ideas.repec.org/a/eee/intfor/v22y2006i2p283-300.html)), band from
  500 fits on resampled days.
- Confidence it beats zero and days of record for 95%: the probabilistic Sharpe ratio (Bailey and López de Prado, 2012).
- Biggest drop in a year: 4,000 years made from backtest days in runs of 5 days on average (stationary bootstrap,
  Politis and Romano, 1994).
- Stress tests: every DK1 quarter since the Nordic balancing market started on 4 March 2025, from
  [Energi Data Service](https://www.energidataservice.dk/tso-electricity/ImbalancePrice). The cap is the highest
  balancing bid allowed, 10,000 €/MWh ([Energinet](https://energinet.dk/media/gzailbuw/implementation-guide-mfrr-eam-april-2023-release-ver-1-2-3-13-11-2023.pdf)).

## Rules to pick from

On the Strategies tab: five rules for day-ahead to imbalance, each with and without the monthly loss limit, next to
the benchmark forecast, always long and always short. Rules in [RULES.md](RULES.md), results in
`results/strategies*.csv`.

- Now: 1 MW whenever the expected gap beats the fee.
- Minimum edge and risk-aware pick their setting each day from what earned most over the 60 days before, the way
  [Bruneel, Schuurmans and Patrinos](https://arxiv.org/abs/2402.01215) tune their risk level on past trades.
  Risk-aware takes the side with the lowest average loss over the worst part of the forecast (CVaR).
- Size by edge trades less on small edges. Volatility target trades less when the gap has been jumping around
  (Moreira and Muir, 2017).
- Ten tries, so each rule also shows its Sharpe after allowing for them (deflated Sharpe, Bailey and López de Prado,
  2014). Judged on the backtest only.
- Backtest: only the volatility target beats now, with a slightly higher Sharpe and a smaller drawdown. The
  loss limit cuts the drawdowns but costs money a day. After allowing for the ten tries, no rule shows a clear edge.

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
