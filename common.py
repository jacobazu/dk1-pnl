"""Sources, fees and measures shared by report.py and sizing.py."""
import numpy as np

RAW = "https://raw.githubusercontent.com/jacobazu"
BATTERY = f"{RAW}/dk1-battery-trade/main"
IMBALANCE = f"{RAW}/dk1-imbalance-forecasting/master"

# fees, phase 0 sources: nord pool fee schedule 2026, esett appendix oct-nov 2026
NP_NOW, NP_SMALL = 0.055, 0.140   # €/MWh day-ahead, member and small participant
NP_FLOOR = 3000 / 365             # small participant: at least 3,000 € a year in variable fees
ESETT_WEEK = 30 / 7               # € a day, every balance responsible party
ESETT_MWH = 0.133                 # €/MWh imbalance fee, denmark
EFF = 0.9                         # battery round trip, as in dk1-battery-trade


def metrics(x, mwh):
    cum = x.cumsum()
    return {"days": len(x), "mean_day": x.mean(), "total": x.sum(), "hit_rate": (x > 0).mean(),
            "per_mwh": x.sum() / mwh.sum(), "worst_day": x.min(), "max_drawdown": (cum.cummax() - cum).max(),
            "sharpe": x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else np.nan}
