"""Step 3 - Build the reporting model and compute the five KPIs.

Output: employee-month fact table for Power BI, and kpi_variants.csv, which applies each
country's local definition to the same data.
"""
import numpy as np
import pandas as pd
from config import *

OUT = dict(index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")


def load():
    emp = pd.read_csv(CLEAN / "employee_clean.csv", dtype={"employee_id": str, "manager_id": str}, encoding="utf-8-sig",
                      parse_dates=["date_of_birth", "grade_start_date", "hire_date", "exit_date"])
    ab = pd.read_csv(CLEAN / "time_off_clean.csv", dtype={"employee_id": str}, encoding="utf-8-sig", parse_dates=["month_end"])
    hist = pd.read_csv(RAW / "ec_job_history_SYNTHETIC.csv", dtype={"employee_id": str}, encoding="utf-8-sig", parse_dates=["effective_start_date"])
    return emp[~emp.reporting_excluded.astype(bool)], ab, hist


def employee_month(emp, ab, hist):
    """One row per employee and month in which they were employed for at least one day."""
    parts = []
    for me in MONTHS:
        first = me.replace(day=1)
        e = emp[(emp.hire_date <= me) & (emp.exit_date.isna() | (emp.exit_date >= first))]
        f = e[["employee_id", "country_code", "employment_type", "fte", "hire_date", "exit_date", "exit_reason"]].copy()
        f["month_end"] = me
        f["headcount"] = (f.exit_date.isna() | (f.exit_date > me)).astype(int)   # last day worked = not in closing headcount
        f["hires"] = (f.hire_date >= first).astype(int)
        f["exits"] = f.exit_date.between(first, me).astype(int)
        a, b = f.hire_date.clip(lower=first), f.exit_date.fillna(me).clip(upper=me) + pd.Timedelta(days=1)
        f["working_days"] = 0
        for c in COUNTRIES:
            m = f.country_code == c
            f.loc[m, "working_days"] = np.busday_count(a[m].values.astype("datetime64[D]"), b[m].values.astype("datetime64[D]"), holidays=holidays_for(c))
        h = hist[hist.effective_start_date <= me].sort_values("effective_start_date").groupby("employee_id").effective_start_date.last()
        f["time_in_grade"] = ((me - f.employee_id.map(h)).dt.days / 365.25).round(4)
        f["tenure"] = (me - f.hire_date).dt.days / 365.25
        parts.append(f)
    f = pd.concat(parts, ignore_index=True)
    f["scheduled_days"] = (f.working_days * f.fte).round(2)
    f["exit_reason"] = f.exit_reason.where(f.exits == 1)
    f["voluntary_exits"] = (f.exit_reason == "Voluntary resignation").astype(int)
    piv = ab.pivot_table(index=["employee_id", "month_end"], columns="absence_type", values="absence_days", aggfunc="sum", fill_value=0).reset_index()
    f = f.merge(piv, how="left", on=["employee_id", "month_end"])
    types = SICK + ["PARENTAL", "OTHER_PAID"]
    f[types] = f[types].fillna(0)
    f["sick_days"] = f[SICK].sum(axis=1)
    f["in_scope"] = f.employment_type.isin(EMPLOYEE_TYPES)
    f["tig_band"] = pd.cut(f.time_in_grade, [-1, 2, 4, 99], labels=["0-2 years", "2-4 years", "over 4 years"], right=False).astype(str)
    f["tenure_band"] = pd.cut(f.tenure, [-1, 2, 5, 10, 99], labels=["0-2 years", "2-5 years", "5-10 years", "over 10 years"], right=False).astype(str)
    return f


# ---- KPI definitions. g = employee-month rows for the last 12 months (one country or the group) ----
def standard(g):
    s, now = g[g.in_scope], g[g.in_scope & (g.month_end == SNAPSHOT) & (g.headcount == 1)]
    avg_hc = s.headcount.sum() / s.month_end.nunique()
    return {"Headcount": len(now), "FTE": now.fte.sum(), "Turnover rate": s.exits.sum() / avg_hc,
            "Absence rate": s.sick_days.sum() / s.scheduled_days.sum(), "Time in grade": now.time_in_grade.mean()}


def local(c, g, opening):
    """Invented, but typical, local definitions - one set per country."""
    now = g[(g.month_end == SNAPSHOT) & (g.headcount == 1)]
    own, s = now[now.in_scope], g[g.in_scope]
    avg = lambda x, col="headcount": x[col].sum() / 12
    op, cl = len(opening[opening.in_scope]), len(own)
    present = own[own.PARENTAL == 0]
    if c == "DE":
        return {"Headcount": (present.employment_type != "Apprentice").sum(), "FTE": present.fte.sum(), "Turnover rate": s.voluntary_exits.sum() / avg(s),
                "Absence rate": s.sick_days.sum() / s.fte.where(s.headcount == 1, 0).sum() / (365 / 12), "Time in grade": own.tenure.mean()}
    if c == "FR":
        return {"Headcount": len(now), "FTE": now.fte.sum(), "Turnover rate": (s.hires.sum() + s.exits.sum()) / 2 / op,
                "Absence rate": (s.sick_days + s.PARENTAL + s.OTHER_PAID).sum() / s.scheduled_days.sum(), "Time in grade": own.time_in_grade.median()}
    if c == "PL":
        return {"Headcount": s[s.month_end == SNAPSHOT].shape[0], "FTE": float(len(own)), "Turnover rate": g.exits.sum() / len(now),
                "Absence rate": s.SICK_SHORT.sum() / s.scheduled_days.sum(), "Time in grade": np.floor(own.time_in_grade).mean()}
    if c == "ES":
        hrs = own.fte * own.country_code.map(lambda x: COUNTRIES[x]["hours"]) / 40
        return {"Headcount": avg(s), "FTE": hrs.sum(), "Turnover rate": s.exit_reason.isin(["Voluntary resignation", "Dismissal"]).sum() / ((op + cl) / 2),
                "Absence rate": s.sick_days.sum() / (avg(s) * 220), "Time in grade": own[own.time_in_grade >= 1].time_in_grade.mean()}
    if c == "NL":
        return {"Headcount": (own.fte >= .6).sum(), "FTE": avg(s.assign(x=s.fte * s.headcount), "x"), "Turnover rate": (s.exits * s.fte).sum() / avg(s.assign(x=s.fte * s.headcount), "x"),
                "Absence rate": (s.SICK_SHORT + s.SICK_LONG).sum() / s.working_days.sum(), "Time in grade": own[own.fte >= .6].time_in_grade.mean()}


RULE_TEXT = {
    "Headcount": dict(STD="Own employees (permanent, fixed-term, apprentice) employed at month-end", DE="Leaves out apprentices and parental leave", FR="Adds contingent workers",
                      PL="Counts everyone employed at any time in the month", ES="12-month average instead of month-end", NL="Leaves out contracts below 0.6 FTE"),
    "FTE": dict(STD="Contract hours / local full-time hours, month-end", DE="Leaves out parental leave", FR="Adds contingent workers",
                PL="Counts every contract as 1.0", ES="Divides by 40 hours in every country", NL="12-month average instead of month-end"),
    "Turnover rate": dict(STD="All exits in 12 months / average month-end headcount", DE="Resignations only", FR="(Hires + exits) / 2 / opening headcount",
                          PL="Adds contingent assignments ending / closing headcount", ES="Leaves out retirements and contract ends", NL="FTE-weighted exits / average FTE"),
    "Absence rate": dict(STD="Sickness and accident days / scheduled working days", DE="Divides by calendar days", FR="Adds parental and other paid leave",
                         PL="Short-term sickness only", ES="Divides by a flat 220 days per head", NL="Leaves out accidents, ignores part-time in the denominator"),
    "Time in grade": dict(STD="Mean years since the current grade started", DE="Years since hire", FR="Median instead of mean",
                          PL="Completed full years only", ES="Leaves out the first year in grade", NL="Leaves out contracts below 0.6 FTE"),
}


def variants(f):
    last12, opening = f[f.month_end > SNAPSHOT - pd.DateOffset(months=12)], f[(f.month_end == pd.Timestamp("2025-11-30")) & (f.headcount == 1)]
    rows = []
    for scope in ["GROUP", *COUNTRIES]:
        g, o = (last12, opening) if scope == "GROUP" else (last12[last12.country_code == scope], opening[opening.country_code == scope])
        for d in ["STD", *COUNTRIES]:
            for k, v in (standard(g) if d == "STD" else local(d, g, o)).items():
                rows.append((k, scope, d, "Group standard" if d == "STD" else f"{COUNTRIES[d]['name']} definition", RULE_TEXT[k][d], float(v)))
    return pd.DataFrame(rows, columns=["kpi", "country_code", "definition_id", "definition", "rule", "value"])


def main():
    emp, ab, hist = load()
    f = employee_month(emp, ab, hist)
    f.to_pickle(CLEAN / "_employee_month.pkl")
    variants(f).to_csv(CLEAN / "kpi_variants.csv", **OUT)
    # Power BI model: no names or birth dates (data minimisation), own employees only
    age = (SNAPSHOT - emp.date_of_birth).dt.days / 365.25
    d = emp[emp.employment_type.isin(EMPLOYEE_TYPES)].assign(age_band=pd.cut(age, [0, 30, 40, 50, 60, 99], labels=["Under 30", "30-39", "40-49", "50-59", "60+"], right=False).astype(object).fillna("Unknown"))
    d[["employee_id", "country_code", "location", "org_unit", "job_family", "grade", "gender", "age_band", "employment_type"]].to_csv(CLEAN / "dim_employee.csv", **OUT)
    x = f[f.in_scope].assign(fte_closing=lambda t: t.fte * t.headcount, tig_closing=lambda t: t.time_in_grade.where(t.headcount == 1), exit_reason=lambda t: t.exit_reason.fillna("-"))
    x[["employee_id", "month_end", "headcount", "fte_closing", "hires", "exits", "voluntary_exits", "exit_reason", "scheduled_days", "sick_days", "SICK_SHORT",
       "SICK_LONG", "WORK_ACCIDENT", "tig_closing", "tig_band", "tenure_band"]].rename(columns=str.lower).to_csv(CLEAN / "fact_employee_month.csv", **OUT)
    pd.DataFrame([(c, v["name"], v["hours"], *v["ret"]) for c, v in COUNTRIES.items()], columns=["country_code", "country", "full_time_hours", "retirement_age_men", "retirement_age_women"]).to_csv(CLEAN / "dim_country.csv", **OUT)
    pd.DataFrame(dict(job_family=FAMILIES)).to_csv(CLEAN / "dim_job_family.csv", **OUT)
    pd.DataFrame(dict(month_end=MONTHS, month_index=range(1, len(MONTHS) + 1), month=MONTHS.strftime("%b %Y"), year=MONTHS.year)).to_csv(CLEAN / "dim_month.csv", **OUT)
    # who may see which country in Power BI (fictional users)
    pd.DataFrame([(f"hr.{c.lower()}@example.com", c) for c in COUNTRIES] + [("hr.de-nl@example.com", c) for c in ("DE", "NL")],
                 columns=["upn", "country_code"]).to_csv(REF / "security_user_country.csv", **OUT)
    s = standard(f[f.month_end > SNAPSHOT - pd.DateOffset(months=12)])
    print("kpis:", {k: round(float(v), 4) for k, v in s.items()}, "| fact rows", int(f.in_scope.sum()))


if __name__ == "__main__":
    main()
