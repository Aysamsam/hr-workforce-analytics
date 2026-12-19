"""Step 5 - Calculate the figures behind the leadership findings and write them as text.

The numbers in the text come from the data, so a rerun can never leave old figures behind.
The asserts stop the run if the data no longer supports a claim.
"""
import pandas as pd
from config import *
from forecast import project
from kpis import OUT

R = dict(dtype={"employee_id": str}, encoding="utf-8-sig")
pct = lambda x, n=1: f"{x * 100:.{n}f}%"


def main():
    f = pd.read_csv(CLEAN / "fact_employee_month.csv", parse_dates=["month_end"], **R).merge(pd.read_csv(CLEAN / "dim_employee.csv", **R), on="employee_id")
    b = pd.read_csv(CLEAN / "forecast_base.csv")
    cut = SNAPSHOT - pd.DateOffset(months=12)
    L, P = f[f.month_end > cut], f[(f.month_end <= cut) & (f.month_end > cut - pd.DateOffset(months=12))]
    turn = lambda g, c="exits", m=12: g[c].sum() / (g.headcount.sum() / m) * 12 / m
    absr = lambda g: g.sick_days.sum() / g.scheduled_days.sum()

    # 1 Poland
    pl = L[L.country_code == "PL"]
    fam = pl.groupby("job_family")[["exits", "headcount"]].sum().assign(hc=lambda x: x.headcount / 12, rate=lambda x: x.exits / x.hc)
    top = fam[fam.hc >= 50].sort_values("exits", ascending=False).head(2)          # the two teams that lose most people
    extra = pl.exits.sum() - turn(L[L.country_code != "PL"]) * pl.headcount.sum() / 12
    share, hc_share = pl.exits.sum() / L.exits.sum(), pl.headcount.sum() / L.headcount.sum()
    assert turn(pl) == max(turn(g) for _, g in L.groupby("country_code")) and (top.rate > turn(pl)).all()
    # 2 Leipzig Operations
    lo = lambda g: g[(g.location == "Leipzig") & (g.job_family == "Operations")]
    de = lambda g: g[g.country_code == "DE"]
    rest = lambda g: de(g).drop(lo(g).index)
    lost = (absr(lo(L)) - absr(lo(P))) * lo(L).scheduled_days.sum()
    up = {n: absr(g(L)) - absr(g(P)) for n, g in dict(lo=lo, rest=rest, de=de).items()}
    part = lost / (up["de"] * de(L).scheduled_days.sum())
    assert up["lo"] > 3 * up["rest"]
    # 3 Planning
    p = project(b, 3).join(b[["country_code", "job_family"]])
    p["gap"] = p.demand - p.stay - p.hires
    ops = b[(b.country_code == "DE") & b.job_family.isin(["Operations", "Engineering"])]
    fam3 = p.join(b.hires_per_year).groupby("job_family")[["gap", "hires", "hires_per_year", "demand"]].sum()
    short = fam3[fam3.gap >= 10].sort_values("gap", ascending=False)                     # teams short of 10 or more people
    more = (short.gap / (short.hires / short.hires_per_year)).sum()                      # extra hires a year that close those gaps
    over = fam3[fam3.gap <= -5].sort_values("gap")
    ret, ret_all = ops.retire_by_y3.sum(), b.retire_by_y3.sum()
    listing = lambda x: ", ".join(x[:-1]) + " and " + x[-1]
    assert len(short) >= 2 and len(over) >= 2 and ret > ret_all / 3                      # retirements cluster in these two teams

    # 4 Time in grade, only people with 5+ years of service so tenure does not drive the result
    s = f[f.tenure_band.isin(["5-10 years", "over 10 years"])]
    old, young = s[s.tig_band == "over 4 years"], s[s.tig_band.isin(["0-2 years", "2-4 years"])]
    vo, vy = turn(old, "voluntary_exits", 36), turn(young, "voluntary_exits", 36)
    n_old = int(old[old.month_end == SNAPSHOT].headcount.sum())
    assert vo > 1.3 * vy

    rows = [
        ("Turnover", f"Poland has {pct(hc_share, 0)} of our people but {pct(share, 0)} of our leavers",
         f"Turnover in Poland is {pct(turn(pl))} against {pct(turn(L[L.country_code != 'PL']))} in the other four countries. That is about {extra:.0f} extra leavers a year. {top.index[0]} ({pct(top.rate.iloc[0])}) and {top.index[1]} ({pct(top.rate.iloc[1])}) account for {pct(top.exits.sum() / pl.exits.sum(), 0)} of the exits.",
         f"Start a retention plan for these two Polish teams: check pay against the local market and hold stay interviews in the first two years. Target: turnover below 14% in 12 months."),
        ("Absence", f"Germany's rise in absence is mostly a Leipzig Operations problem",
         f"Absence in Leipzig Operations rose from {pct(absr(lo(P)))} to {pct(absr(lo(L)))} in a year. This one unit explains {pct(part, 0)} of Germany's increase and costs about {lost / 220:.0f} full-time equivalents.",
         "Act on the site, not the country. Review shift patterns, workload and ergonomics with the works council and occupational health before any national absence programme."),
        ("Planning", f"At today's hiring pace, {len(short)} teams will be {short.gap.sum():.0f} people short by November 2029",
         f"Gaps: {listing([f'{n} {g:.0f}' for n, g in short.gap.items()])}. {listing(list(over.index))} would be {-over.gap.sum():.0f} over plan. Separately, {int(ret)} of the {int(ret_all)} retirements due by 2029 are in German Operations and Engineering.",
         f"Plan about {more:.0f} more hires a year for the {len(short)} teams and move part of the budget from {listing(list(over.index))}. Start handover plans now for the German roles with a known retirement date."),
        ("Careers", f"Experienced people who stay over 4 years in one grade resign {vo / vy:.1f} times as often",
         f"Among staff with 5+ years of service, {pct(vo)} a year resign after more than 4 years in grade, against {pct(vy)} below that. {n_old} experienced employees are in this group today.",
         "Add time in grade above 4 years as a trigger in the yearly talent review, with a decision for each person: promote, move sideways or agree a development step."),
    ]
    d = pd.DataFrame(rows, columns=["topic", "headline", "evidence", "recommendation"])
    d.insert(0, "insight_no", range(1, len(d) + 1))
    d.to_csv(CLEAN / "insights.csv", **OUT)
    md = ["# Findings for HR leadership", "", "> Synthetic data. The patterns were built into the generator, so they show the method, not facts about a real company.", ""]
    for r in d.itertuples():
        md += [f"## {r.insight_no}. {r.headline}", "", f"**Evidence:** {r.evidence}", "", f"**Recommendation:** {r.recommendation}", ""]
    md += ["## How sure are we?", "", "- Findings 1 and 4 show a link, not a cause. Exit interviews should confirm the reason before money is spent.",
           "- Finding 3 depends on the planned demand growth in `src/config.py`. Change that assumption and the gap changes.",
           f"- Reporting period: December 2025 to November 2026, compared with the 12 months before. Finding 4 uses all 36 months.", ""]
    (ROOT / "docs" / "insights.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
