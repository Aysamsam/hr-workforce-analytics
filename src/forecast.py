"""Step 4 - Three-year headcount forecast by job family.

For each country and job family:
  staff left after t years = (headcount today - staff reaching retirement age by year t) * (1 - attrition)^t
  hires still there        = hires per year * sum over k=1..t of (1 - attrition)^(t-k+0.5)
  gap                      = needed headcount - staff left - hires still there
Retirement is taken from birth dates, so it is left out of the attrition rate (no double count).
Small cells are noisy: each cell's attrition is blended with the group rate for its job family.
"""
import numpy as np
import pandas as pd
from config import *

K = 50  # a cell with 50 average heads gets half its own rate, half the job-family rate


def base(f, emp, asof, months):
    """Headcount, attrition, retirements and hires per country x job family, using data up to `asof` only."""
    s = f[f.in_scope & (f.month_end <= asof) & (f.month_end > asof - pd.DateOffset(months=months))]
    now = s[(s.month_end == asof) & (s.headcount == 1)].merge(emp[["employee_id", "date_of_birth", "gender"]], on="employee_id")
    ret = np.where(now.gender == "F", now.country_code.map(lambda c: COUNTRIES[c]["ret"][1]), now.country_code.map(lambda c: COUNTRIES[c]["ret"][0]))
    to_ret = ret - (asof - now.date_of_birth).dt.days / 365.25            # unknown birth date -> never counted
    idx = pd.MultiIndex.from_product([COUNTRIES, FAMILIES], names=["country_code", "job_family"])
    key = ["country_code", "job_family"]
    b = pd.DataFrame(index=idx)
    b["headcount_now"] = now.groupby(key).size()
    for y in (1, 2, 3):
        b[f"retire_by_y{y}"] = now[to_ret <= y].groupby(key).size()
    avg = s.groupby(key).headcount.sum() / months
    lv = s[(s.exits == 1) & (s.exit_reason != "Retirement")].groupby(key).size().reindex(idx, fill_value=0) * 12 / months
    fam = lv.groupby("job_family").sum() / avg.groupby("job_family").sum()
    b["attrition_rate"] = (lv + K * fam.reindex(idx, level="job_family")) / (avg + K)
    b["hires_per_year"] = s[s.month_end > asof - pd.DateOffset(months=12)].groupby(key).hires.sum()
    b["demand_growth"] = [DEMAND_GROWTH[j] for _, j in idx]
    return b.fillna(0).reset_index()


def project(b, t, hiring=1.0):
    a = b.attrition_rate
    stay = (b.headcount_now - b[f"retire_by_y{t}"]) * (1 - a) ** t
    hires = b.hires_per_year * hiring * sum((1 - a) ** (t - k + .5) for k in range(1, t + 1))
    return pd.DataFrame(dict(stay=stay, hires=hires, demand=b.headcount_now * (1 + b.demand_growth) ** t))


def backtest(f, emp):
    """Stand at Nov 2025, predict how many of those employees are still here in Nov 2026."""
    past = pd.Timestamp("2025-11-30")
    b = base(f, emp, past, 24)
    b["predicted"] = project(b, 1).stay
    ids = f[f.in_scope & (f.month_end == past) & (f.headcount == 1)].employee_id
    still = f[(f.month_end == SNAPSHOT) & (f.headcount == 1) & f.employee_id.isin(ids)]
    r = b.groupby("job_family")[["headcount_now", "predicted"]].sum().rename(columns={"headcount_now": "headcount_nov_2025"})
    r["actual"] = still.groupby("job_family").size()
    r.loc["Total"] = r.sum()
    r["error_pct"] = (r.predicted / r.actual - 1) * 100
    return r.round(1).reset_index()


def main():
    from kpis import load, OUT
    emp, _, _ = load()
    f = pd.read_pickle(CLEAN / "_employee_month.pkl").merge(emp[["employee_id", "job_family"]], on="employee_id")
    b = base(f, emp, SNAPSHOT, 36)
    b.round(5).to_csv(CLEAN / "forecast_base.csv", **OUT)
    bt = backtest(f, emp)
    bt.to_csv(CLEAN / "forecast_backtest.csv", **OUT)
    p = project(b, 3); g = p.groupby(b.job_family).sum().loc[FAMILIES]; g["gap"] = g.demand - g.stay - g.hires
    print("forecast (year 3):\n", g.round(0), "\n total gap", round(g.gap.sum()), "\nbacktest:\n", bt.to_string())


if __name__ == "__main__":
    main()
