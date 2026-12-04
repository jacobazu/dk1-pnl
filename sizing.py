"""Sizing and loss limit as in RULES.md (4 Dec 2026). Needs results/daily.csv from report.py.
Writes results/variants_daily.csv and results/variants.csv."""
import math

import numpy as np
import pandas as pd

from common import BATTERY, ESETT_WEEK, IMBALANCE, NP_FLOOR, NP_NOW, NP_SMALL, metrics

FEE_IMB = 0.188           # €/MWh, as in dk1-imbalance-forecasting
LAGS = 7
JUDGE_LIVE = "2027-03-01"  # imbalance sizing, live only


def nw_p(x, lags=LAGS):
    x = np.asarray(x, float)
    n, e = len(x), x - x.mean()
    var = e @ e / n
    for lag in range(1, lags + 1):
        var += 2 * (1 - lag / (lags + 1)) * (e[lag:] @ e[:-lag]) / n
    return math.erfc(abs(x.mean() / math.sqrt(var / n)) / math.sqrt(2)) if var > 0 else np.nan


def holm(p):
    p = pd.Series(p).dropna()
    order, out, run = p.sort_values().index, {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(p) - i) * p[k]))
        out[k] = run
    return out


def fixed_cost(mwh):
    # small trader, paid whatever the size: the yearly floor top-up and esett's weekly fee
    return max(0.0, NP_FLOOR - np.mean(mwh) * NP_SMALL) + ESETT_WEEK


def with_limit(base, pnl, small, fixed):
    """monthly loss limit: L = 3 x median |base| over the 60 days before the month"""
    pnl, small = pnl.copy(), small.copy()
    for month, idx in base.groupby(base.index.to_period("M")).groups.items():
        before = base[base.index < month.start_time].iloc[-60:]
        if len(before) < 30:
            continue
        limit, total, stopped = 3 * before.abs().median(), 0.0, False
        for d in idx:
            if stopped:
                pnl[d], small[d] = 0.0, -fixed
                continue
            total += pnl[d]
            stopped = total < -limit
    return pnl, small


daily = pd.read_csv("results/daily.csv", parse_dates=["date"])
daily = daily[~daily["backfilled"]]
rows = []


def add(strategy, kind, variant, pnl, small, mwh):
    for d, a, b, w in zip(pnl.index, pnl, small, mwh):
        rows.append({"strategy": strategy, "kind": kind, "variant": variant, "date": d.date(), "pnl": a, "pnl_small": b, "mwh": w})


# battery: sizing from the width of its own scenarios
lim = pd.read_csv(f"{BATTERY}/results/limit_daily.csv")
lim = lim[lim["limit"] == "none"].assign(date=lambda x: pd.to_datetime(x["date"])).set_index("date").sort_index()
w = lim["planned"] - lim["worst_5pct_ex_ante"]
m = w.shift(1).rolling(60, min_periods=30).median()
size_b = (m / w).clip(0.25, 1).where(w > 0, 1.0).fillna(1.0)

for kind in ["backtest", "live"]:
    g = daily[(daily["strategy"] == "Battery, day-ahead only") & (daily["kind"] == kind)].set_index("date")
    if g.empty:
        continue
    fx = fixed_cost(g["mwh"])
    var_small = g["pnl"] - g["mwh"] * (NP_SMALL - NP_NOW)  # small-trader p&l before fixed costs
    add("Battery, day-ahead only", kind, "base", g["pnl"], var_small - fx, g["mwh"])
    p, s = with_limit(g["pnl"], g["pnl"], var_small - fx, fx)
    add("Battery, day-ahead only", kind, "limit", p, s, g["mwh"])
    if kind == "backtest":  # width is saved for the backtest only
        sz = size_b.reindex(g.index).fillna(1.0)
        fxs = fixed_cost(g["mwh"] * sz)
        ps, ss = g["pnl"] * sz, var_small * sz - fxs
        add("Battery, day-ahead only", kind, "sized", ps, ss, g["mwh"] * sz)
        p, s = with_limit(g["pnl"], ps, ss, fxs)
        add("Battery, day-ahead only", kind, "sized + limit", p, s, g["mwh"] * sz)

# imbalance: limit on daily p&l; sizing per quarter from the live log
for kind in ["backtest", "live"]:
    g = daily[(daily["strategy"] == "Day-ahead to imbalance") & (daily["kind"] == kind)].set_index("date")
    fx = fixed_cost(g["mwh"])
    var_small = g["pnl"] - g["mwh"] * (NP_SMALL - NP_NOW)
    add("Day-ahead to imbalance", kind, "base", g["pnl"], var_small - fx, g["mwh"])
    p, s = with_limit(g["pnl"], g["pnl"], var_small - fx, fx)
    add("Day-ahead to imbalance", kind, "limit", p, s, g["mwh"])

log = pd.read_csv(f"{IMBALANCE}/forecasts/da_imbalance_log.csv")
log = log[(log["model"] == "ens") & (log["position"] != 0)].drop_duplicates("time", keep="last")
out = pd.read_csv(f"{IMBALANCE}/results/outcomes.csv").drop_duplicates("time", keep="last")
q = log.merge(out[["time", "spread"]], on="time").dropna(subset=["spread"])
pr = q[["down", "none", "up"]].clip(lower=1e-9)
q["sure"] = 1 + (pr * np.log(pr)).sum(axis=1) / np.log(3)
q["date"] = pd.to_datetime(q["date"])
days = pd.to_datetime(sorted(q["date"].unique()))
size_q = pd.Series(1.0, index=q.index)
for d in days:
    before = q[(q["date"] < d) & (q["date"] >= d - pd.Timedelta(days=60))]
    if before["date"].nunique() >= 10:
        now = q["date"] == d
        size_q[now] = (q.loc[now, "sure"] / before["sure"].median()).clip(0.25, 1)
q["size"] = size_q
q["mwh"] = 0.25 * q["size"].abs()
q["pnl"] = 0.25 * q["size"] * (q["position"] * q["spread"] - q["position"].abs() * FEE_IMB)
qd = q.groupby("date").agg(pnl=("pnl", "sum"), mwh=("mwh", "sum"))
q["pnl1"] = 0.25 * (q["position"] * q["spread"] - q["position"].abs() * FEE_IMB)
base_q = q.groupby("date")["pnl1"].sum()
fxs = fixed_cost(qd["mwh"])
small_q = qd["pnl"] - qd["mwh"] * (NP_SMALL - NP_NOW) - fxs
add("Day-ahead to imbalance", "live", "sized", qd["pnl"], small_q, qd["mwh"])
p, s = with_limit(base_q, qd["pnl"], small_q, fxs)
add("Day-ahead to imbalance", "live", "sized + limit", p, s, qd["mwh"])
live_check = daily[(daily["strategy"] == "Day-ahead to imbalance") & (daily["kind"] == "live")].set_index("date")["pnl"]
print("imbalance live, quarters rebuilt vs repo's daily p&l, largest gap €:",
      round((base_q - live_check).abs().max(), 2), "over", len(base_q.index.intersection(live_check.index)), "days")

v = pd.DataFrame(rows)
v.round(3).to_csv("results/variants_daily.csv", index=False)

res = []
for (s, k), g in v.groupby(["strategy", "kind"]):
    base = g[g["variant"] == "base"].set_index("date")
    ps = {}
    for var, h in g.groupby("variant"):
        h = h.set_index("date")
        common = h.index.intersection(base.index)
        for fees, col in [("as in the repos", "pnl"), ("small trader", "pnl_small")]:
            r = {"strategy": s, "kind": k, "variant": var, "fees": fees} | metrics(h[col], h["mwh"])
            if var != "base" and fees == "as in the repos":
                r["diff_day"] = (h.loc[common, col] - base.loc[common, col]).mean()
                r["p"] = ps[var] = nw_p(h.loc[common, col] - base.loc[common, col])
            res.append(r)
    r_df = pd.DataFrame(res)
    for var, ph in holm(ps).items():
        sel = (r_df["strategy"] == s) & (r_df["kind"] == k) & (r_df["variant"] == var) & (r_df["fees"] == "as in the repos")
        r_df.loc[sel, "p_holm"] = ph
    res = r_df.to_dict("records")

r = pd.DataFrame(res)
base = r[r["variant"] == "base"].set_index(["strategy", "kind", "fees"])
better = []
for _, x in r.iterrows():
    b = base.loc[(x["strategy"], x["kind"], x["fees"])]
    better.append(x["sharpe"] > b["sharpe"] and x["max_drawdown"] < b["max_drawdown"] if x["variant"] != "base" else np.nan)
r["better"] = better
judged = ((r["strategy"] == "Battery, day-ahead only") & (r["kind"] == "backtest")) | \
         ((r["strategy"] == "Day-ahead to imbalance") & (r["kind"] == "backtest") & (r["variant"] == "limit"))
r["verdict"] = np.where(r["variant"] == "base", "",
                np.where(judged & (r["fees"] == "as in the repos"), np.where(r["better"] == True, "better", "not better"),
                np.where((r["strategy"] == "Day-ahead to imbalance") & r["variant"].str.contains("sized"),
                         f"judged {JUDGE_LIVE}", "shown")))
r.round(4).to_csv("results/variants.csv", index=False)
cols = ["strategy", "kind", "variant", "fees", "days", "mean_day", "hit_rate", "max_drawdown", "sharpe", "diff_day", "p_holm", "verdict"]
print(r[cols].round(2).to_string(index=False))
