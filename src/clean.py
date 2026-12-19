"""Step 2 - Find, fix and log data-quality errors in the raw extract.

Principle: fix a value only when another field proves the right answer. Anything that would
need a guess goes to a data steward ("open") instead of being silently repaired.
Every finding is one line in dq_issue_log.csv; the scorecard is an aggregation of that log.
"""
import re
import pandas as pd
from config import *

RULES = {  # id: (dimension, what is checked, treatment)
    "U1": ("Uniqueness", "Exact duplicate employee rows", "Duplicate row removed"),
    "U2": ("Uniqueness", "Same employee ID with conflicting values", "Most recently modified row kept"),
    "U3": ("Uniqueness", "Duplicate time-off records", "Duplicate record removed"),
    "C1": ("Completeness", "Country code missing", "Taken from location and legal entity"),
    "C2": ("Completeness", "Manager missing", "Head of org unit set as interim manager"),
    "C3": ("Completeness", "FTE missing", "Weekly hours / full-time hours"),
    "C4": ("Completeness", "Grade missing", "Latest grade in job history"),
    "V1": ("Validity", "Country code not ISO 3166 alpha-2", "Mapped to ISO code"),
    "V2": ("Validity", "FTE outside 0-1", "Percentage converted, checked against weekly hours"),
    "V3": ("Validity", "Grade not in format G01-G12", "Reformatted"),
    "V4": ("Validity", "Job family not in catalogue", "Mapped to catalogue value"),
    "V5": ("Validity", "Hire date not in ISO format", "Parsed with day first"),
    "V6": ("Validity", "Birth date implausible", "Open: set to unknown, local HR to confirm"),
    "V7": ("Validity", "Negative absence days", "Open: record excluded, local HR to confirm"),
    "V8": ("Validity", "Absence longer than the working month", "Open: record excluded, local HR to confirm"),
    "K1": ("Consistency", "Country code contradicts location and legal entity", "Location and legal entity win (2 of 3)"),
    "K2": ("Consistency", "Manager ID unknown or manager has left", "Head of org unit set as interim manager"),
    "K3": ("Consistency", "Employee is their own manager", "Head of org unit set as interim manager"),
    "K4": ("Consistency", "Status active although exit date has passed", "Status derived from exit date"),
    "K5": ("Consistency", "Exit date before hire date", "Open: employee held out of reporting"),
    "K6": ("Consistency", "Absence total differs from time-off records", "Recalculated from time-off records"),
}
OPEN = {"V6", "V7", "V8", "K5"}
TIME_OFF_RULES = {"U3", "V7", "V8"}
ISO = {"deu": "DE", "germany": "DE", "d": "DE", "ger": "DE", "fra": "FR", "france": "FR", "f": "FR", "pol": "PL", "poland": "PL",
       "polska": "PL", "esp": "ES", "spain": "ES", "españa": "ES", "sp": "ES", "nld": "NL", "netherlands": "NL", "holland": "NL", "ned": "NL"}
ISO |= {c.lower(): c for c in COUNTRIES}
FAMILY_LOOKUP = {f.lower().replace("&", "and"): f for f in FAMILIES}
log = []


def flag(rule, rows, field, new=None):
    """Log one finding per row. `rows` still holds the old values."""
    for i, r in rows.iterrows():
        log.append((rule, r.employee_id, r.get("_country"), field, r.get(field), None if new is None else new[i], "Open" if rule in OPEN else "Fixed"))


def parse_dates(s):
    iso = s.str.match(r"^\d{4}-\d{2}-\d{2}$", na=True)
    out = pd.to_datetime(s.where(iso), format="%Y-%m-%d")
    return out.fillna(pd.to_datetime(s.where(~iso).str.replace(".", "/", regex=False), format="%d/%m/%Y")), iso


def clean_master(df, hist):
    df = df.copy()
    df["_country"] = df.location.map(SITE_COUNTRY)                       # trusted country, used for logging
    # --- uniqueness ---
    d = df.duplicated()
    flag("U1", df[d], "employee_id"); df = df[~d]
    df = df.sort_values("last_modified", ascending=False)
    d = df.duplicated("employee_id")
    flag("U2", df[d], "last_modified"); df = df[~d].sort_values("employee_id").reset_index(drop=True)

    # --- country: ISO format, gaps, then 2-of-3 vote with location and legal entity ---
    by_site, by_entity = df.location.map(SITE_COUNTRY), df.legal_entity.map(ENTITY_COUNTRY)
    miss = df.country_code.isna()
    iso = df.country_code.str.strip().str.lower().map(ISO)
    flag("C1", df[miss], "country_code", by_site)
    bad = ~miss & (df.country_code != iso)
    flag("V1", df[bad], "country_code", iso)
    clash = ~miss & (iso != by_site) & (by_site == by_entity)
    flag("K1", df[clash], "country_code", by_site)
    df["country_code"] = iso.where(~miss & ~clash, by_site)

    # --- dates ---
    for c in ["date_of_birth", "grade_start_date", "exit_date", "last_modified", "hire_date"]:
        new, ok = parse_dates(df[c])
        if c == "hire_date":
            flag("V5", df[~ok], c, new.dt.strftime("%Y-%m-%d"))
        df[c] = new
    young = (df.hire_date - df.date_of_birth).dt.days / 365.25
    bad = ~young.between(15, 75)
    flag("V6", df[bad], "date_of_birth"); df.loc[bad, "date_of_birth"] = pd.NaT

    # --- FTE, grade, job family ---
    calc = (df.weekly_hours / df.standard_weekly_hours).round(2)
    flag("C3", df[df.fte.isna()], "fte", calc)
    bad = df.fte.notna() & ~df.fte.between(0.01, 1)
    assert ((df.fte[bad] / 100).round(2) == calc[bad]).all(), "FTE percentage does not match weekly hours"
    flag("V2", df[bad], "fte", calc); df["fte"] = df.fte.where(df.fte.notna() & ~bad, calc)
    latest = df.employee_id.map(hist.sort_values("effective_start_date").groupby("employee_id").grade.last()).map(lambda g: f"G{int(g):02d}")
    miss = df.grade.isna()
    flag("C4", df[miss], "grade", latest)
    fmt = df.grade.map(lambda g: f"G{int(re.sub(r'\D', '', g)):02d}", na_action="ignore")
    bad = ~miss & (fmt != df.grade)
    flag("V3", df[bad], "grade", fmt); df["grade"] = fmt.where(~miss, latest)
    fam = df.job_family.str.strip().str.lower().str.replace("&", "and").map(FAMILY_LOOKUP)
    bad = fam != df.job_family
    flag("V4", df[bad], "job_family", fam); df["job_family"] = fam

    # --- exit logic ---
    bad = df.exit_date < df.hire_date
    flag("K5", df[bad], "exit_date"); df["reporting_excluded"] = bad
    bad = df.exit_date.notna() & (df.employee_status != "Terminated")
    flag("K4", df[bad], "employee_status", pd.Series("Terminated", df.index)); df.loc[bad, "employee_status"] = "Terminated"

    # --- managers (checked for active staff only) ---
    active = df.exit_date.isna()
    act_ids = set(df[active].employee_id)
    cand = df[active & (df.employment_type == "Permanent")]
    # interim manager = highest grade in the org unit; the unit head reports to the country head
    ranked = cand.sort_values(["grade", "hire_date"], ascending=[False, True])
    unit_head, country_head = ranked.groupby("org_unit").employee_id.first(), ranked.groupby("country_code").employee_id.first()
    top = df.loc[df.manager_id == "TOP", "employee_id"].iloc[0]
    interim = df.org_unit.map(unit_head)
    interim = interim.where(interim != df.employee_id, df.country_code.map(country_head))
    interim = interim.where(interim != df.employee_id, top)
    miss, self_ = active & df.manager_id.isna(), active & (df.manager_id == df.employee_id)
    ghost = active & ~miss & ~self_ & ~df.manager_id.isin(act_ids | {"TOP"})
    for rule, m in (("C2", miss), ("K2", ghost), ("K3", self_)):
        flag(rule, df[m], "manager_id", interim)
    df["manager_is_interim"] = miss | ghost | self_
    df["manager_id"] = interim.where(df.manager_is_interim, df.manager_id)
    return df


def clean_time_off(ab, emp):
    ab = ab.assign(_country=ab.employee_id.map(emp.set_index("employee_id").country_code), month_end=pd.to_datetime(ab.month_end))
    d = ab.duplicated()
    flag("U3", ab[d], "absence_days"); ab = ab[~d]
    neg, long_ = ab.absence_days < 0, ab.absence_days > 23
    flag("V7", ab[neg], "absence_days"); flag("V8", ab[long_], "absence_days")
    return ab[~neg & ~long_].drop(columns="_country")


def scorecard(raw, raw_ab, emp):
    """One row per rule and country: records checked, found, fixed, still open."""
    lg = pd.DataFrame(log, columns=["rule_id", "employee_id", "country_code", "field", "old_value", "new_value", "status"])
    n_emp = raw.location.map(SITE_COUNTRY).value_counts()
    n_abs = raw_ab.employee_id.map(emp.set_index("employee_id").country_code).value_counts()
    rows = []
    for r, (dim, desc, action) in RULES.items():
        for c in COUNTRIES:
            x = lg[(lg.rule_id == r) & (lg.country_code == c)]
            rows.append((r, dim, desc, action, c, int((n_abs if r in TIME_OFF_RULES else n_emp)[c]), len(x), int((x.status == "Fixed").sum()), int((x.status == "Open").sum())))
    return lg, pd.DataFrame(rows, columns=["rule_id", "dimension", "rule", "treatment", "country_code", "records_checked", "issues_found", "issues_fixed", "issues_open"])


def main():
    S = dict(dtype={"employee_id": str, "manager_id": str}, encoding="utf-8-sig")
    raw = pd.read_csv(RAW / "ec_employee_master_SYNTHETIC.csv", **S)
    ab = pd.read_csv(RAW / "ec_time_off_SYNTHETIC.csv", **S)
    hist = pd.read_csv(RAW / "ec_job_history_SYNTHETIC.csv", parse_dates=["effective_start_date"], **S)
    emp = clean_master(raw, hist)
    ab_clean = clean_time_off(ab, emp)
    last12 = ab_clean[(ab_clean.month_end > SNAPSHOT - pd.DateOffset(months=12)) & ab_clean.absence_type.isin(SICK)]
    recalc = emp.employee_id.map(last12.groupby("employee_id").absence_days.sum()).fillna(0)
    excluded = {l[1] for l in log if l[0] in ("V7", "V8")}              # total differs for a known reason: not a new finding
    bad = (recalc != emp.absence_days_l12m) & ~emp.employee_id.isin(excluded)
    flag("K6", emp[bad], "absence_days_l12m", recalc); emp["absence_days_l12m"] = recalc
    lg, sc = scorecard(raw, ab, emp)
    emp = emp.drop(columns="_country")
    out = dict(index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    emp.to_csv(CLEAN / "employee_clean.csv", **out); ab_clean.to_csv(CLEAN / "time_off_clean.csv", **out)
    lg.to_csv(CLEAN / "dq_issue_log.csv", **out); sc.to_csv(CLEAN / "dq_scorecard.csv", **out)
    print(f"clean: {len(raw)} -> {len(emp)} employees; {len(lg)} issues found, {(lg.status == 'Fixed').sum()} fixed, {(lg.status == 'Open').sum()} open")


if __name__ == "__main__":
    main()
