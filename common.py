"""Sources, fees and measures shared by report.py, sizing.py, worst.py and risk.py."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

RAW = "https://raw.githubusercontent.com/jacobazu"
BATTERY = f"{RAW}/dk1-battery-trade/main"
IMBALANCE = f"{RAW}/dk1-imbalance-forecasting/master"

# fees, phase 0 sources: nord pool fee schedule 2026, esett appendix oct-nov 2026
NP_NOW, NP_SMALL = 0.055, 0.140   # €/MWh day-ahead, member and small participant
NP_FLOOR = 3000 / 365             # small participant: at least 3,000 € a year in variable fees
ESETT_WEEK = 30 / 7               # € a day, every balance responsible party
ESETT_MWH = 0.133                 # €/MWh imbalance fee, denmark
EFF = 0.9                         # battery round trip, as in dk1-battery-trade

# stress tests: highest nordic mFRR bid (energinet mFRR EAM guide 2023), first day of 15-min imbalance prices on EDS
CAP = 10000                       # €/MWh
EAM_START = "2025-03-04"          # nordic mFRR energy activation market


def metrics(x, mwh):
    cum = x.cumsum()
    return {"days": len(x), "mean_day": x.mean(), "total": x.sum(), "hit_rate": (x > 0).mean(),
            "per_mwh": x.sum() / mwh.sum(), "worst_day": x.min(), "max_drawdown": (cum.cummax() - cum).max(),
            "sharpe": x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else np.nan}


def eds(dataset, start, end, columns=None):
    # energi data service, dk1. waits and tries again when it says too many calls
    q = {"start": start, "end": end, "filter": '{"PriceArea":["DK1"]}', "limit": 0}
    if columns:
        q["columns"] = columns
    url = f"https://api.energidataservice.dk/dataset/{dataset}?" + urllib.parse.urlencode(q)
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return pd.DataFrame(json.load(r)["records"])
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 5:
                raise
            time.sleep(int(e.headers.get("Retry-After", 60)) + 2)
