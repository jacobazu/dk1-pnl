"""P&L report for the paper strategies, read from the other repos' result files.
Writes results/daily.csv, results/metrics.csv and results/cumulative.png."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RAW = "https://raw.githubusercontent.com/jacobazu"
BATTERY = f"{RAW}/dk1-battery-trade/main"
IMBALANCE = f"{RAW}/dk1-imbalance-forecasting/master"

# fees, phase 0 sources: nord pool fee schedule 2026, esett appendix oct-nov 2026
NP_NOW, NP_SMALL = 0.055, 0.140   # €/MWh day-ahead, member and small participant
NP_FLOOR = 3000 / 365             # small participant: at least 3,000 € a year in variable fees
ESETT_WEEK = 30 / 7               # € a day, every balance responsible party
EFF = 0.9                         # battery round trip, as in dk1-battery-trade


def battery():
    # backtest: costs already in the plan (fee 0.055 + wear), MWh sold per day
    c = pd.read_csv(f"{BATTERY}/results/cost_daily.csv")
    c = c[(c["case"] == "main") & (c["plan"] == "in the plan")]
    bt = pd.DataFrame({"date": c["date"], "pnl": c["net"], "mwh": c["sold"] * (1 + 1 / EFF), "kind": "backtest"})
    live = []
    for f, star in [("live_scored.csv", False), ("live_scored_backfill.csv", True)]:
        d = pd.read_csv(f"{BATTERY}/opportunity/{f}")
        live.append(pd.DataFrame({"date": d["date"], "pnl": d["day-ahead only"], "backfilled": star}))
    lv = pd.concat(live).dropna(subset=["pnl"]).drop_duplicates("date", keep="first")
    lv["mwh"] = bt["mwh"].mean()  # not saved live, backtest average
    lv["kind"] = "live"
    return pd.concat([bt.assign(backfilled=False), lv]).assign(strategy="Battery, day-ahead only")


def imbalance():
    s = pd.read_csv(f"{IMBALANCE}/results/da_imbalance_summary.csv").set_index("strategy")
    mwh = 24 * s.at["ens", "traded"]  # 1 MW, share of quarters with a position
    bt = pd.read_csv(f"{IMBALANCE}/results/da_imbalance_daily.csv")
    lv = pd.read_csv(f"{IMBALANCE}/results/da_imbalance_live.csv")
    out = [pd.DataFrame({"date": bt["date"], "pnl": bt["ens"], "kind": "backtest"}),
           pd.DataFrame({"date": lv["date"], "pnl": lv["ens"], "kind": "live"})]
    return pd.concat(out).assign(mwh=mwh, backfilled=False, strategy="Day-ahead to imbalance")


d = pd.concat([battery(), imbalance()], ignore_index=True)
d["date"] = pd.to_datetime(d["date"])
d["backfilled"] = d["backfilled"].astype(bool)
d = d.sort_values(["strategy", "kind", "date"])

# small trader: higher fee per MWh, the yearly floor spread over the days, esett's weekly fee
extra = d["mwh"] * (NP_SMALL - NP_NOW)
floor_gap = (NP_FLOOR - d.groupby(["strategy", "kind"])["mwh"].transform("mean") * NP_SMALL).clip(lower=0)
d["pnl_small"] = d["pnl"] - extra - floor_gap - ESETT_WEEK


def metrics(x, mwh):
    cum = x.cumsum()
    return {"days": len(x), "mean_day": x.mean(), "total": x.sum(), "hit_rate": (x > 0).mean(),
            "per_mwh": x.sum() / mwh.sum(), "worst_day": x.min(), "max_drawdown": (cum.cummax() - cum).max(),
            "sharpe": x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else np.nan}


rows = []
for (s, k), g in d.groupby(["strategy", "kind"]):
    g = g[~g["backfilled"]]  # starred days are shown, not counted
    for fees, col in [("as in the repos", "pnl"), ("small trader", "pnl_small")]:
        rows.append({"strategy": s, "kind": k, "fees": fees, "from": g["date"].min().date(),
                     "to": g["date"].max().date()} | metrics(g[col], g["mwh"]))
m = pd.DataFrame(rows)

d["date"] = d["date"].dt.date
d.round(3).to_csv("results/daily.csv", index=False)
m.round(4).to_csv("results/metrics.csv", index=False)
print(m.round(2).to_string(index=False))

# cumulative backtest p&l, both fee cases
fig, ax = plt.subplots(figsize=(9, 4))
colors = {"Battery, day-ahead only": "#1b9e77", "Day-ahead to imbalance": "#d95f02"}
bt = d[d["kind"] == "backtest"]
for s, g in bt.groupby("strategy"):
    x = pd.to_datetime(g["date"])
    ax.plot(x, g["pnl"].cumsum(), color=colors[s], lw=2, label=f"{s}, fees as in the repos")
    ax.plot(x, g["pnl_small"].cumsum(), color=colors[s], lw=1.5, ls="--", label=f"{s}, small trader")
ax.axhline(0, color="#999", lw=0.8)
ax.set_ylabel("€, 1 MW, cumulative")
ax.legend(frameon=False, fontsize=8)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig("results/cumulative.png", dpi=150)
