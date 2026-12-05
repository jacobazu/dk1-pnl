"""Strategy rules for day-ahead to imbalance, as in RULES.md (5 Dec 2026): P&L per rule, backtest and live.
Writes results/strategies_daily.csv, strategies.csv and strategies_choices.csv, and adds the next day's positions to
results/strategies_positions_log.csv."""
import os
import urllib.error

import numpy as np
import pandas as pd
from scipy import stats

from common import EAM_START, ESETT_MWH, IMBALANCE, NP_NOW, eds

FEE = NP_NOW + ESETT_MWH
FIRST_SAVED = pd.Timestamp("2026-12-07")      # first delivery day with positions saved before it starts
KS = [0, 1, 2, 5, 10, 20]                     # minimum edge, €/MWh
AS = {0: None, 0.1: "90", 0.25: "75", 0.5: "50"}  # risk-aware: a and the tail share 1 - a
RULES = ["now", "edge", "size", "vol", "risk"]
NAMES = {"now": "Now", "edge": "Minimum edge", "size": "Size by edge", "vol": "Volatility target",
         "risk": "Risk-aware", "clim": "Benchmark forecast", "long": "Always long", "short": "Always short"}
LOG = "results/strategies_positions_log.csv"
DAY = pd.Timedelta(days=1)


def read(path):
    try:
        return pd.read_csv(f"{IMBALANCE}/{path}")
    except urllib.error.HTTPError:  # not there yet
        return None


# quarters: backtest, live (scored) and the next day (positions only)
tails = [f"{s}{n}" for s in ("low", "high") for n in ("90", "75", "50")]
log = read("forecasts/da_imbalance_log.csv")
ens = log[log["model"] == "ens"].drop_duplicates("time")
clim = (log[log["model"] == "clim"].drop_duplicates("time")[["time", "expected", "position"]]
        .rename(columns={"expected": "expected_clim", "position": "pos_clim"}))
out = read("results/outcomes.csv").drop_duplicates("time")[["time", "spread"]].rename(columns={"spread": "gap"})
scored = set(read("results/da_imbalance_live.csv")["date"])
tl = [x.assign(tails_star=star) for x, star in [(read("forecasts/da_imbalance_tails_log.csv"), False),
                                                (read("results/da_imbalance_tails_backfill.csv"), True)] if x is not None]
tl = pd.concat(tl).drop_duplicates("time")[["time", *tails, "tails_star"]] if tl else pd.DataFrame(columns=["time", *tails, "tails_star"])

lv = ens.merge(clim, on="time", how="left").merge(out, on="time", how="left").merge(tl, on="time", how="left")
now_dk = pd.Timestamp.now(tz="Europe/Copenhagen")
starts = pd.to_datetime(lv["date"]).dt.tz_localize("Europe/Copenhagen")
lv["kind"] = np.where(lv["date"].isin(scored), "live", np.where(starts > now_dk, "next", ""))
lv = lv[lv["kind"] != ""]

bt = read("results/da_imbalance_quarters.csv")
if bt is not None:
    bt = bt.rename(columns={"spread": "gap"}).assign(kind="backtest", tails_star=False)
    bt["position"] = np.sign(bt["expected"]) * (bt["expected"].abs() > FEE)
    bt["pos_clim"] = np.sign(bt["expected_clim"]) * (bt["expected_clim"].abs() > FEE)
cols = ["date", "time", "kind", "expected", "position", "pos_clim", "gap", *tails, "tails_star"]
Q = pd.concat([x[cols] for x in (bt, lv) if x is not None], ignore_index=True)
Q["date"] = pd.to_datetime(Q["date"])
Q = Q.sort_values("time").reset_index(drop=True)

E, G = Q["expected"].to_numpy(float), Q["gap"].to_numpy(float)
now = Q["position"].to_numpy(float)  # the saved live position, the same rule on the backtest


def qpnl(x):
    return 0.25 * (x * G - np.abs(x) * FEE)


def risk_pos(a):
    # long, short or nothing: lowest average loss over the worst share 1 - a of the forecast
    if a == 0:
        return now
    lo, hi = Q[f"low{AS[a]}"].to_numpy(float), Q[f"high{AS[a]}"].to_numpy(float)
    cl, cs = FEE - lo, FEE + hi
    x = np.where((cl < 0) & (cl <= cs), 1.0, np.where((cs < 0) & (cs < cl), -1.0, 0.0))
    return np.where(np.isnan(lo) | np.isnan(hi), np.nan, x)


by_day = Q.groupby("date").indices
days = pd.DatetimeIndex(sorted(by_day))
is_scored = pd.Series({d: Q.at[by_day[d][0], "kind"] in ("backtest", "live") for d in days})


def daily(x):
    return pd.Series(qpnl(x)).groupby(Q["date"]).sum(min_count=1)


edge_pos = {k: now * (np.abs(E) >= k) for k in KS}
risk_all = {a: risk_pos(a) for a in AS}
edge_pnl = pd.DataFrame({k: daily(x) for k, x in edge_pos.items()})
risk_pnl = pd.DataFrame({a: daily(x) for a, x in risk_all.items()})


def before(D):
    # scored days D-61 to D-2
    return [d for d in days[(days >= D - 61 * DAY) & (days <= D - 2 * DAY)] if is_scored[d]]


def pick(table, D):
    w = table.loc[table.index.isin(before(D))].dropna()
    return w.columns[int(np.argmax(w.sum().to_numpy()))] if len(w) >= 30 else None


# spread of the gap over the 7 days up to 09:00 the day before, every dk1 quarter
h = eds("ImbalancePrice", EAM_START, (days.max() + 2 * DAY).strftime("%Y-%m-%d"),
        columns="TimeDK,SpotPriceEUR,ImbalancePriceEUR").dropna()
h["t"] = pd.to_datetime(h["TimeDK"])
h = h.sort_values("t")
gap_h = (h["ImbalancePriceEUR"] - h["SpotPriceEUR"]).to_numpy()
t_h, c1, c2 = h["t"].to_numpy(), np.concatenate([[0], np.cumsum(gap_h)]), np.concatenate([[0], np.cumsum(gap_h ** 2)])
cal = pd.date_range(days.min() - 61 * DAY, days.max())
s = {}
for D in cal:
    i, j = np.searchsorted(t_h, np.datetime64(D - 8 * DAY + pd.Timedelta(hours=9))), np.searchsorted(t_h, np.datetime64(D - DAY + pd.Timedelta(hours=9)))
    n = j - i
    s[D] = np.sqrt(max(0.0, (c2[j] - c2[i] - (c1[j] - c1[i]) ** 2 / n) / (n - 1))) if n > 1 else np.nan
s = pd.Series(s)

pos = {r: np.full(len(Q), np.nan) for r in RULES}
choices = []
for D in days:
    idx = by_day[D]
    k, a = pick(edge_pnl, D), pick(risk_pnl, D)
    win = before(D)
    m = np.median(np.abs(np.concatenate([E[by_day[d]] for d in win]))) if len(win) >= 30 else np.nan
    sb = s[(s.index >= D - 60 * DAY) & (s.index < D)].dropna()
    vol = min(1.0, sb.median() / s[D]) if len(sb) >= 30 and s[D] > 0 else 1.0
    pos["now"][idx] = now[idx]
    pos["edge"][idx] = edge_pos[0 if k is None else k][idx]
    pos["size"][idx] = now[idx] * (np.minimum(1, np.abs(E[idx]) / m) if m > 0 else 1)
    pos["vol"][idx] = now[idx] * vol
    pos["risk"][idx] = risk_all[0 if a is None else a][idx]
    choices.append({"date": D.date(), "k": k, "a": a, "m": m, "s": s[D], "vol_mw": vol})


def stops(p, D_all):
    # monthly loss limit on the rule's own daily p&l, with the days settled when the position is taken (up to D-2)
    out, stop = p.copy(), pd.Series(False, index=D_all)
    for D in D_all:
        month = D.to_period("M").start_time
        earlier = p[(p.index < month)].dropna().iloc[-60:]
        if len(earlier) < 30:
            continue
        settled = out[(out.index >= month) & (out.index <= D - 2 * DAY)].sum()
        if settled < -3 * earlier.abs().median():
            stop[D] = True
            if D in out.index:
                out[D] = 0.0
    return out, stop


# saved positions: the next day once, never changed
saved = pd.read_csv(LOG, parse_dates=["date"]) if os.path.exists(LOG) else pd.DataFrame(columns=["date", "time", "rule", "limit", "mw"])
new = []
rows = []
for r in RULES:
    p = daily(pos[r])
    stop = stops(p, days)[1]
    for lim in (False, True):
        mw = pos[r] * (1 - stop.reindex(Q["date"]).to_numpy()) if lim else pos[r]
        for D in days[(days >= FIRST_SAVED)]:
            if Q.at[by_day[D][0], "kind"] == "next" and not ((saved["date"] == D) & (saved["rule"] == r) & (saved["limit"] == lim)).any():
                idx = by_day[D]
                if not np.isnan(mw[idx]).any():
                    new.append(pd.DataFrame({"date": D.date(), "time": Q["time"].to_numpy()[idx], "rule": r, "limit": lim, "mw": np.round(mw[idx], 4)}))
        # live days with saved positions use them
        x = pd.Series(mw, index=Q.index)
        sv = saved[(saved["rule"] == r) & (saved["limit"] == lim)]
        on_log = Q["time"].isin(sv["time"])
        if on_log.any():
            x[on_log] = Q.loc[on_log, "time"].map(sv.set_index("time")["mw"]).to_numpy()
        pnl = pd.Series(qpnl(x.to_numpy())).groupby(Q["date"]).sum(min_count=1)
        logged = pd.Series(on_log.to_numpy()).groupby(Q["date"]).all()
        tstar = Q["tails_star"].fillna(False).astype(bool).groupby(Q["date"]).any()
        for D in days:
            kind = Q.at[by_day[D][0], "kind"]
            if kind == "next" or np.isnan(pnl[D]):
                continue
            star = kind == "live" and not logged[D] and not (r == "now" and not lim)
            if r == "risk" and kind == "live" and tstar[D]:
                star = True
            rows.append({"date": D.date(), "kind": kind, "rule": r, "limit": lim, "pnl": pnl[D], "star": star})

for ref, x in [("clim", Q["pos_clim"].to_numpy(float)), ("long", np.ones(len(Q))), ("short", -np.ones(len(Q)))]:
    pnl = pd.Series(qpnl(x)).groupby(Q["date"]).sum(min_count=1)
    for D in days:
        kind = Q.at[by_day[D][0], "kind"]
        if kind != "next" and not np.isnan(pnl[D]):
            rows.append({"date": D.date(), "kind": kind, "rule": ref, "limit": False, "pnl": pnl[D], "star": False})

d = pd.DataFrame(rows)
if new:
    pd.concat(([saved.assign(date=saved["date"].dt.date)] if len(saved) else []) + new).to_csv(LOG, index=False)


def measures(x):
    x = np.asarray(x, float)
    sr = x.mean() / x.std(ddof=1) if len(x) > 2 and x.std(ddof=1) > 0 else np.nan
    cum = np.concatenate([[0], np.cumsum(x)])
    es = np.sort(x)[:max(1, int(np.ceil(0.025 * len(x))))].mean()
    return {"days": len(x), "mean_day": x.mean(), "total": x.sum(), "hit_rate": (x > 0).mean(), "worst_day": x.min(),
            "max_drawdown": (np.maximum.accumulate(cum) - cum).max(), "es975": es, "sharpe": sr * np.sqrt(365), "sr": sr,
            "skew": stats.skew(x), "kurt": stats.kurtosis(x, fisher=False)}


def psr(m, sr0=0.0):
    # probabilistic sharpe (bailey and lopez de prado 2012), daily sharpe against sr0
    v = 1 - m["skew"] * m["sr"] + (m["kurt"] - 1) / 4 * m["sr"] ** 2
    return stats.norm.cdf((m["sr"] - sr0) * np.sqrt(m["days"] - 1) / np.sqrt(v)) if v > 0 and m["days"] > 2 else np.nan


# backtest from its 61st day, so every rule has its 60 days before
bt_days = sorted(d.loc[d["kind"] == "backtest", "date"].unique())
first = bt_days[60] if len(bt_days) > 60 else None
res = []
for (rule, lim, kind), g in d.groupby(["rule", "limit", "kind"]):
    g = g[~g["star"]]
    if kind == "backtest":
        g = g[g["date"] >= first] if first else g.iloc[:0]
    if len(g) < 3:
        continue
    m = measures(g.sort_values("date")["pnl"])
    res.append({"rule": rule, "label": NAMES[rule], "limit": lim, "kind": kind, "from": g["date"].min(),
                "to": g["date"].max(), **m, "psr": psr(m)})
res = pd.DataFrame(res)

# deflated sharpe over the 10 tries, and the verdict, backtest only
tries = res[(res["kind"] == "backtest") & res["rule"].isin(RULES)]
if len(tries):
    g = 0.5772156649
    v = tries["sr"].var(ddof=1)
    sr0 = np.sqrt(v) * ((1 - g) * stats.norm.ppf(1 - 1 / len(tries)) + g * stats.norm.ppf(1 - 1 / (len(tries) * np.e)))
    res["dsr"] = [psr(r, sr0) if r["kind"] == "backtest" and r["rule"] in RULES else np.nan for _, r in res.iterrows()]
    base = res[(res["kind"] == "backtest") & (res["rule"] == "now") & ~res["limit"]].iloc[0]
    res["verdict"] = [("better" if r["sharpe"] > base["sharpe"] and r["max_drawdown"] < base["max_drawdown"] else "not better")
                      if r["kind"] == "backtest" and r["rule"] in RULES and not (r["rule"] == "now" and not r["limit"]) else ""
                      for _, r in res.iterrows()]

d.round(2).to_csv("results/strategies_daily.csv", index=False)
res.drop(columns=["sr"]).round(4).to_csv("results/strategies.csv", index=False)
pd.DataFrame(choices).round(3).to_csv("results/strategies_choices.csv", index=False)
print(res[["rule", "limit", "kind", "days", "mean_day", "total", "worst_day", "max_drawdown", "sharpe"]
          + [c for c in ("dsr", "verdict") if c in res]].round(2).to_string(index=False))
print(f"{len(new)} new saved day(s) of positions")
