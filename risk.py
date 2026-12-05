"""Risk of the paper strategies: bad days and the tail, checks on live days, drops, where the imbalance P&L came
from, stress tests. Writes results/risk_*.csv."""
import numpy as np
import pandas as pd
from scipy import stats

from common import CAP, EAM_START, ESETT_MWH, IMBALANCE, NP_NOW, eds

FEE = NP_NOW + ESETT_MWH
IMB = "Day-ahead to imbalance"
rng = np.random.default_rng(1)

d = pd.read_csv("results/daily.csv")
d = d[~d["backfilled"]]  # starred days are shown, not counted


def var_es(x, level):
    # historical: the day only (1 - level) of days are worse than, and the average of those days
    v = np.quantile(x, 1 - level)
    return v, x[x <= v].mean()


def psr(x):
    # probabilistic sharpe against 0 and days of record for 95% (bailey and lopez de prado 2012)
    sr = x.mean() / x.std(ddof=1)
    v = 1 - stats.skew(x) * sr + (stats.kurtosis(x, fisher=False) - 1) / 4 * sr ** 2
    if v <= 0:
        return np.nan, np.nan
    p = stats.norm.cdf(sr * np.sqrt(len(x) - 1) / np.sqrt(v))
    return p, 1 + v * (stats.norm.ppf(0.95) / sr) ** 2 if sr > 0 else np.nan


def drawdown(x):
    # biggest fall from a high, starting at 0. one row per path
    x = np.atleast_2d(x)
    c = np.concatenate([np.zeros((len(x), 1)), np.cumsum(x, axis=1)], axis=1)
    return (np.maximum.accumulate(c, axis=1) - c).max(axis=1)


def paths(x, days=365, n=4000, block=5):
    # stationary bootstrap (politis and romano 1994): runs of days in a row, 5 on average
    start = rng.integers(len(x), size=(n, days))
    new = rng.random((n, days)) < 1 / block
    idx = start.copy()
    for t in range(1, days):
        idx[:, t] = np.where(new[:, t], start[:, t], (idx[:, t - 1] + 1) % len(x))
    return x[idx]


def gpd(x):
    # generalised pareto on the losses of the worst 10% of days, if at least 10% of days lose
    loss = -x
    u = np.quantile(loss, 0.9)
    if u <= 0:
        return None
    xi, _, beta = stats.genpareto.fit(loss[loss > u] - u, floc=0)
    return u, xi, beta, (loss > u).mean()


def every(fit, loss):
    # days between losses this big
    u, xi, beta, zeta = fit
    p = zeta * stats.genpareto.sf(loss - u, xi, 0, beta)
    return 1 / p if p > 0 else np.inf


def level(fit, days):
    # loss reached once every so many days
    u, xi, beta, zeta = fit
    return u + stats.genpareto.isf(1 / (days * zeta), xi, 0, beta)


def kupiec(k, n, p):
    # share of misses against the expected share (kupiec 1995)
    ph = k / n
    l0 = (n - k) * np.log(1 - p) + (k * np.log(p) if k else 0)
    l1 = ((n - k) * np.log(1 - ph) if k < n else 0) + (k * np.log(ph) if k else 0)
    return stats.chi2.sf(-2 * (l0 - l1), 1)


def zone(c):
    # basel zones: green below 95% cumulative chance, red from 99.99%
    return "green" if c < 0.95 else "amber" if c < 0.9999 else "red"


tail, checks, curves, drops = [], [], [], []
for s, g in d.groupby("strategy"):
    bt = g.loc[g["kind"] == "backtest", "pnl"].to_numpy()
    lv = g.loc[g["kind"] == "live", "pnl"].to_numpy()
    fit = gpd(bt)
    boot = [f for f in (gpd(rng.choice(bt, len(bt))) for _ in range(500)) if f] if fit else []
    dd = drawdown(paths(bt))
    drops.append(pd.DataFrame({"strategy": s, "pct": np.arange(101), "drawdown": np.percentile(dd, np.arange(101))}))
    if fit:
        days = np.geomspace(1 / fit[3], 365 * 100, 60)
        b = np.array([level(f, days) for f in boot])
        curves.append(pd.DataFrame({"strategy": s, "years": days / 365, "loss": level(fit, days),
                                    "lo": np.nanquantile(b, 0.05, axis=0), "hi": np.nanquantile(b, 0.95, axis=0)}))

    for kind, x in [("backtest", bt), ("live", lv)]:
        if len(x) < 2:
            continue
        k = max(1, int(np.ceil(0.05 * len(x))))
        worst = x.min()
        p, rec = psr(x)
        row = {"strategy": s, "kind": kind, "days": len(x), "mean": x.mean(), "total": x.sum(),
               "var95": var_es(x, 0.95)[0], "var99": var_es(x, 0.99)[0], "es975": var_es(x, 0.975)[1],
               "worst": worst, "worst_days": -worst / x.mean() if x.mean() > 0 and worst < 0 else np.nan,
               "without_best": x.sum() - np.sort(x)[-k:].sum(), "without_worst": x.sum() - np.sort(x)[:k].sum(),
               "psr": p, "record_days": rec, "skew": stats.skew(x), "kurtosis": stats.kurtosis(x, fisher=False),
               "max_dd": drawdown(x)[0]}
        if kind == "backtest":
            row |= {"dd_median": np.median(dd), "dd_p95": np.quantile(dd, 0.95),
                    "dd_tail": dd[dd >= np.quantile(dd, 0.95)].mean()}
        if fit and worst < 0:
            # years between days this bad, 1,000 at most (some refits say never)
            e = np.minimum([every(f, -worst) if -worst > f[0] else np.nan for f in boot], 365_000) / 365
            row |= {"gpd_u": fit[0], "gpd_xi": fit[1], "gpd_beta": fit[2],
                    "every_years": min(every(fit, -worst) if -worst > fit[0] else 1 / (bt <= worst).mean(), 365_000) / 365,
                    "every_lo": np.nanquantile(e, 0.05), "every_hi": np.nanquantile(e, 0.95)}
        tail.append(row)

    # the backtest's numbers against the live days
    n = len(lv)
    if n:
        for lvl in (0.95, 0.99):
            v = var_es(bt, lvl)[0]
            k = int((lv < v).sum())
            checks.append({"strategy": s, "measure": f"var{round(lvl * 100)}", "days": n, "worse": k,
                           "expected": n * (1 - lvl), "line": v, "kupiec_p": kupiec(k, n, 1 - lvl),
                           "light": zone(stats.binom.cdf(k, n, 1 - lvl))})
        # size of the misses: acerbi and szekely (2014) Z1, against live-length draws of backtest days
        v, es = var_es(bt, 0.975)
        miss = lv[lv < v]
        size = (miss / es).mean() if len(miss) and es < 0 else np.nan
        sims = rng.choice(bt, (20000, n))
        m = sims < v
        cnt = m.sum(axis=1)
        zs = np.where(m, sims / es, 0).sum(axis=1)[cnt > 0] / cnt[cnt > 0]
        p = (1 + (zs >= size).sum()) / (1 + len(zs)) if not np.isnan(size) else np.nan
        checks.append({"strategy": s, "measure": "es975", "days": n, "worse": len(miss), "expected": n * 0.025,
                       "line": es, "size": size, "p": p, "light": "green" if np.isnan(p) else zone(1 - p)})

# where the live imbalance p&l came from, per quarter
log = pd.read_csv(f"{IMBALANCE}/forecasts/da_imbalance_log.csv")
log = log[log["model"] == "ens"].drop_duplicates("time", keep="first")
out = pd.read_csv(f"{IMBALANCE}/results/outcomes.csv").drop_duplicates("time", keep="first")
live = d[(d["strategy"] == IMB) & (d["kind"] == "live")]
q = log.merge(out[["time", "spread"]], on="time")
q = q[q["date"].isin(live["date"])].copy()
q["pnl"] = 0.25 * (q["position"] * q["spread"] - q["position"].abs() * FEE)
q["hour"] = pd.to_datetime(q["time"], utc=True).dt.tz_convert("Europe/Copenhagen").dt.hour
print(f"{len(q)} live quarters, {q['pnl'].sum():.0f} € (daily file {live['pnl'].sum():.0f} €)")


def buckets(by, col, edges, labels):
    g = q.groupby(pd.cut(col, edges, right=False, labels=labels), observed=False)
    return pd.DataFrame({"by": by, "bucket": labels, "order": range(len(labels)), "quarters": g.size().to_numpy(),
                         "traded": g["position"].apply(lambda p: (p != 0).sum()).to_numpy(),
                         "pnl": g["pnl"].sum().to_numpy()})


t1, t2 = (np.quantile(q["spot_fc"], [1 / 3, 2 / 3]) / 10).round() * 10
where = pd.concat([
    buckets("gap", q["spread"].abs(), [0, 50, 200, 500, np.inf], ["under 50", "50-200", "200-500", "500 and up"]),
    buckets("spot", q["spot_fc"], [-np.inf, t1, t2, np.inf], [f"under {t1:.0f}", f"{t1:.0f}-{t2:.0f}", f"{t2:.0f} and up"]),
    buckets("hour", q["hour"], np.arange(25), [f"{h:02d}" for h in range(24)]),
    buckets("edge", q["expected"].abs(), [0, 2, 5, 10, np.inf], ["under 2", "2-5", "5-10", "10 and up"]),
])

# stress tests on every dk1 quarter since the nordic mFRR market started (start and end in danish time)
end = (pd.Timestamp.now(tz="Europe/Copenhagen").normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
h = eds("ImbalancePrice", EAM_START, end, columns="TimeUTC,TimeDK,SpotPriceEUR,ImbalancePriceEUR")
h = h.dropna().sort_values("TimeUTC").reset_index(drop=True)
h["gap"] = h["ImbalancePriceEUR"] - h["SpotPriceEUR"]
h["day"], h["hour"], h["month"] = h["TimeDK"].str[:10], h["TimeUTC"].str[:13], h["TimeDK"].str[:7]


def stamp(t, clock=True):
    t = pd.Timestamp(t)
    return f"{t.day} {t:%b %Y}" + (f" {t:%H:%M}" if clock else "")


wrong = 0.25 * (h["gap"].abs() + FEE)
hours = wrong.groupby(h["hour"]).sum()
long = (0.25 * (h["gap"] - FEE)).groupby(h["day"]).sum()
short = (0.25 * (-h["gap"] - FEE)).groupby(h["day"]).sum()
latest = log[log["date"] == log["date"].max()].copy()
latest["clock"] = pd.to_datetime(latest["time"], utc=True).dt.tz_convert("Europe/Copenhagen").dt.strftime("%H:%M")
pos = h["TimeDK"].str[11:16].map(latest.drop_duplicates("clock").set_index("clock")["position"]).fillna(0)
book = (0.25 * (pos * h["gap"] - pos.abs() * FEE)).groupby(h["day"]).sum()
spot = h["SpotPriceEUR"].median()
stress = pd.DataFrame([
    ("Worst quarter, wrong side", -wrong.max(), stamp(h.at[wrong.idxmax(), "TimeDK"])),
    ("Worst hour, wrong side every quarter", -hours.max(), stamp(h.loc[h["hour"] == hours.idxmax(), "TimeDK"].iloc[0])),
    ("Worst day, long all day", long.min(), stamp(long.idxmin(), False)),
    ("Worst day, short all day", short.min(), stamp(short.idxmin(), False)),
    (f"Positions for {stamp(latest['date'].iloc[0], False)} on their worst day", book.min(), stamp(book.idxmin(), False)),
    ("Price at the cap for a quarter, wrong side", -0.25 * (CAP - spot + FEE), ""),
    ("Price at the cap for an hour, wrong side", -(CAP - spot + FEE), ""),
], columns=["scenario", "pnl", "when"])
spikes = h.groupby("month").agg(quarters=("gap", "size"), over_500=("gap", lambda x: (x.abs() >= 500).sum()),
                                over_1000=("gap", lambda x: (x.abs() >= 1000).sum())).reset_index()
print(f"stress: {len(h)} quarters from {h['day'].min()} to {h['day'].max()}")

pd.DataFrame(tail).round(4).to_csv("results/risk_tail.csv", index=False)
pd.DataFrame(checks).round(4).to_csv("results/risk_checks.csv", index=False)
pd.concat(curves).round(2).to_csv("results/risk_tailcurve.csv", index=False)
pd.concat(drops).round(1).to_csv("results/risk_drawdown.csv", index=False)
where.round(2).to_csv("results/risk_where.csv", index=False)
stress.round(1).to_csv("results/risk_stress.csv", index=False)
spikes.to_csv("results/risk_spikes.csv", index=False)
print(pd.DataFrame(tail)[["strategy", "kind", "var95", "es975", "worst", "psr", "record_days", "every_years"]].round(2).to_string(index=False))
print(pd.DataFrame(checks).round(3).to_string(index=False))
print(stress.round(0).to_string(index=False))
