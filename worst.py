"""Worst live day of day-ahead to imbalance, per quarter: position, spot, imbalance price, P&L.
Writes results/worst_day.csv."""
import pandas as pd

from common import ESETT_MWH, IMBALANCE, NP_NOW, eds

d = pd.read_csv("results/daily.csv")
d = d[(d["strategy"] == "Day-ahead to imbalance") & (d["kind"] == "live") & ~d["backfilled"]]
day = d.loc[d["pnl"].idxmin(), "date"]

log = pd.read_csv(f"{IMBALANCE}/forecasts/da_imbalance_log.csv")
log = log[(log["date"] == day) & (log["model"] == "ens")].drop_duplicates("time", keep="first")
log["TimeUTC"] = log["time"].str[:19]

# prices from energi data service, the same source the imbalance repo scores on (start and end in danish time)
end = (pd.Timestamp(day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
prices = eds("ImbalancePrice", day + "T00:00", end + "T00:00")

q = log.merge(prices, on="TimeUTC").sort_values("TimeDK")
fee = NP_NOW + ESETT_MWH
out = pd.DataFrame({"date": day, "time": q["TimeDK"].str[11:16], "position": q["position"],
                    "spot": q["SpotPriceEUR"], "imbalance": q["ImbalancePriceEUR"]})
out["pnl"] = 0.25 * (out["position"] * (out["imbalance"] - out["spot"]) - out["position"].abs() * fee)
out.round(2).to_csv("results/worst_day.csv", index=False)
print(day, len(out), "quarters,", round(out["pnl"].sum()), "€ (daily file", round(d["pnl"].min()), "€)")
