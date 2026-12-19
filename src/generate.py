"""Step 1 - Simulate a synthetic workforce, then plant data-quality errors in the extract.

The simulation runs month by month from Nov 2023 to Nov 2026, so hires, exits, promotions
and absences are consistent with each other. The error-free version is kept in data/truth
only to grade the cleaning step; the cleaning code never reads it.
"""
import numpy as np
import pandas as pd
from faker import Faker
from config import *

rng = np.random.default_rng(SEED)
DAY = pd.Timedelta(days=1)

MIX = {  # share of each job family per country, in FAMILIES order
    "DE": [.38, .10, .20, .07, .10, .05, .07, .03], "FR": [.30, .12, .12, .08, .18, .08, .08, .04],
    "PL": [.14, .08, .10, .26, .06, .18, .14, .04], "ES": [.34, .14, .08, .05, .17, .12, .07, .03],
    "NL": [.10, .26, .12, .14, .18, .08, .08, .04]}
GROWTH_3Y = [-.06, .02, .03, .20, .00, .05, .00, .00]
VOLUNTARY = dict(DE=.050, FR=.060, PL=.120, ES=.070, NL=.090)       # yearly base rate
VOL_FAMILY = dict(zip(FAMILIES, [.9, 1.0, .8, 1.45, 1.1, 1.5, .9, .9]))
SICK_COUNTRY = dict(DE=1.12, FR=1.05, PL=.90, ES=1.00, NL=.95)
SICK_FAMILY = dict(zip(FAMILIES, [1.35, 1.2, .8, .7, .8, 1.15, .8, .8]))

fakers = {c: Faker(v["locale"]) for c, v in COUNTRIES.items()}
for i, f in enumerate(fakers.values()):
    f.seed_instance(SEED + i)

people, history = [], []


def new_person(country, family, hire=None, contingent=False):
    """Create one person. hire=None means part of the opening stock at Nov 2023."""
    conf, start = COUNTRIES[country], pd.Timestamp("2023-11-30")
    female = rng.random() < {"Operations": .27, "Engineering": .22, "IT & Digital": .30,
                             "Human Resources": .70, "Customer Service": .60}.get(family, .47)
    ret = conf["ret"][int(female)]
    if hire is None:
        mean = 35 if country == "PL" else 52 if (country, family) in {("DE", "Operations"), ("DE", "Engineering")} else 42
        age = float(np.clip(rng.normal(mean, 8 if country == "PL" else 10.5), 19, ret - .1))
        tenure = min(rng.gamma(1.6, max(age - 20, 1) * .25), age - 18)
        hire, ref = start - pd.Timedelta(days=int(tenure * 365.25)), start
    else:
        age, tenure, ref = float(np.clip(rng.normal(32, 8), 18.5, 58)), 0, hire
    etype = "Contingent" if contingent else rng.choice(EMPLOYEE_TYPES, p=[.93, .05, .02] if age < 25 or tenure < 3 else [1, 0, 0])
    grade = int(np.clip(round(rng.normal(2.5 + (age - 20) * .11 + (family in FAMILIES[2:5]) * 1.3, 1.3)), 1, 12))
    tig = min(rng.gamma(1.5, 1.9), tenure)
    part = rng.random() < (.42 if country == "NL" else .24 if female else .07)
    p = dict(employee_id=str(10000001 + len(people)), first_name=(fakers[country].first_name_female if female else fakers[country].first_name_male)(),
             last_name=fakers[country].last_name(), gender="F" if female else "M",
             date_of_birth=(ref - pd.Timedelta(days=int(age * 365.25))), country_code=country,
             legal_entity=conf["entity"], location=str(rng.choice(conf["sites"], p=[.58, .42])), job_family=family,
             grade=grade, grade_start_date=ref - pd.Timedelta(days=int(tig * 365.25)), hire_date=hire,
             exit_date=pd.NaT, exit_reason=None, employment_type=str(etype),
             fte=float(rng.choice([.5, .6, .8])) if part and etype != "Apprentice" else 1.0, _ret=ret,
             _long=0, _parental=0)
    if tenure == 0:
        p["grade_start_date"] = hire
    p["org_unit"] = f"{country}-{p['location'][:3].upper().replace('Ó', 'O')}-{FAMILY_CODE[family]}"
    people.append(p)
    history.append((p["employee_id"], grade, p["grade_start_date"]))
    return p


def simulate():
    absences, cal = [], {c: holidays_for(c) for c in COUNTRIES}
    end_target = {(c, f): COUNTRIES[c]["n"] * s for c in COUNTRIES for f, s in zip(FAMILIES, MIX[c])}
    active = []
    for (c, f), n in end_target.items():
        active += [new_person(c, f) for _ in range(round(n / (1 + GROWTH_3Y[FAMILIES.index(f)])))]
        active += [new_person(c, f, contingent=True) for _ in range(round(n * .035))]

    for m, month_end in enumerate(MONTHS):
        first = month_end.replace(day=1)
        rand_day = lambda: first + pd.Timedelta(days=int(rng.integers(0, month_end.day)))
        # hires: steer each country/family towards its target
        for (c, f), n in end_target.items():
            g = GROWTH_3Y[FAMILIES.index(f)]
            target = n / (1 + g) * (1 + g * (m + 1) / len(MONTHS))
            have = sum(p["country_code"] == c and p["job_family"] == f and p["employment_type"] != "Contingent" for p in active)
            active += [new_person(c, f, rand_day()) for _ in range(rng.binomial(max(round(target - have), 0), .75))]
            if rng.random() < n * .035 / 14:
                active.append(new_person(c, f, rand_day(), contingent=True))
        still = []
        for p in active:
            c, f = p["country_code"], p["job_family"]
            age, ten = (first - p["date_of_birth"]).days / 365.25, (first - p["hire_date"]).days / 365.25
            tig = (first - p["grade_start_date"]).days / 365.25
            # --- exit ---
            vol = VOLUNTARY[c] * VOL_FAMILY[f] * (1.6 if ten < 1 else 1.5 if ten < 2 else 1 if ten < 5 else .7 if ten < 10 else .45)
            vol *= 1.9 if tig > 4 else 1
            risks = {"Voluntary resignation": vol / 12, "Dismissal": .016 / 12, "Other": .002 / 12,
                     "Retirement": .60 if age >= p["_ret"] else .02 if age >= p["_ret"] - 1 else 0}
            if p["employment_type"] == "Fixed-term":
                risks["End of fixed-term contract"] = .03
            if p["employment_type"] == "Contingent":
                risks = {"End of assignment": .07}
            u, acc = rng.random(), 0
            for reason, r in risks.items():
                acc += r
                if u < acc and ten > 0:
                    p["exit_date"], p["exit_reason"] = max(rand_day(), p["hire_date"] + DAY), reason
                    break
            # --- absence, in full-day equivalents ---
            if p["employment_type"] != "Contingent":
                a = max(first, p["hire_date"])
                b = p["exit_date"] if pd.notna(p["exit_date"]) else month_end
                wd = np.busday_count(a.date(), (b + DAY).date(), holidays=cal[c])
                cap = wd * p["fte"]
                k = SICK_COUNTRY[c] * SICK_FAMILY[f]
                if p["location"] == "Leipzig" and f == "Operations" and month_end > pd.Timestamp("2025-11-30"):
                    k *= 1.7
                add = lambda t, d: absences.append((p["employee_id"], month_end, t, round(min(d, cap) * 2) / 2))
                if p["_parental"]:
                    p["_parental"] -= 1
                    add("PARENTAL", cap)
                elif p["_long"]:
                    p["_long"] -= 1
                    add("SICK_LONG", cap)
                else:
                    if rng.random() < .165 * k:
                        add("SICK_SHORT", (1 + rng.geometric(.30)) * p["fte"])
                    if rng.random() < .0038 * k * (1.6 if age > 50 else 1):
                        p["_long"] = int(rng.integers(2, 8))
                    if f in ("Operations", "Supply Chain") and rng.random() < .003:
                        add("WORK_ACCIDENT", rng.integers(2, 12) * p["fte"])
                    if rng.random() < .02:
                        add("OTHER_PAID", rng.integers(1, 4) * p["fte"])
                    if 25 < age < 42 and rng.random() < .0035:
                        p["_parental"] = int(rng.integers(4, 13) if p["gender"] == "F" else rng.integers(1, 3))
            # --- promotion ---
            if pd.isna(p["exit_date"]):
                if p["grade"] < 12 and tig > 1 and rng.random() < (.10 if f == "Operations" else .19) / 12:
                    p["grade"] += 1
                    p["grade_start_date"] = rand_day()
                    if p["grade_start_date"] < p["hire_date"]:
                        p["grade_start_date"] = p["hire_date"]
                    history.append((p["employee_id"], p["grade"], p["grade_start_date"]))
                still.append(p)
        active = still

    absn = pd.DataFrame(absences, columns=["employee_id", "month_end", "absence_type", "absence_days"])
    absn = absn[absn.absence_days > 0].groupby(["employee_id", "month_end", "absence_type"], as_index=False).sum()
    return pd.DataFrame(people), absn, pd.DataFrame(history, columns=["employee_id", "grade", "effective_start_date"])


def add_derived(df, absn):
    """Manager hierarchy, weekly hours, status and the 12-month absence total."""
    df["manager_id"] = None
    staff = df[(df.exit_date.isna()) & (df.employment_type == "Permanent")].sort_values(["grade", "hire_date"], ascending=[False, True])
    md = {c: g.employee_id.iloc[0] for c, g in staff.groupby("country_code")}
    used = set(md.values())
    ceo = md["DE"]
    for unit, g in df.groupby("org_unit"):
        cand = [e for e in staff[staff.org_unit == unit].employee_id if e not in used]
        leads = cand[:1 + len(g) // 16]
        used.update(leads)
        head = leads[0]
        for pos, (i, r) in enumerate(g.iterrows()):
            mgr = leads[1:][pos % (len(leads) - 1)] if len(leads) > 1 else head
            df.at[i, "manager_id"] = (md[r.country_code] if r.employee_id == head else head if r.employee_id in leads else mgr)
    for c, e in md.items():
        df.loc[df.employee_id == e, "manager_id"] = ceo if e != ceo else "TOP"
    std = df.country_code.map(lambda c: COUNTRIES[c]["hours"])
    df["standard_weekly_hours"], df["weekly_hours"] = std, (std * df.fte).round(2)
    on_leave = set(absn[(absn.month_end == SNAPSHOT) & (absn.absence_type == "PARENTAL")].employee_id)
    df["employee_status"] = np.where(df.exit_date.notna(), "Terminated", np.where(df.employee_id.isin(on_leave), "Leave of absence", "Active"))
    last12 = absn[(absn.month_end > SNAPSHOT - pd.DateOffset(months=12)) & absn.absence_type.isin(SICK)]
    df["absence_days_l12m"] = df.employee_id.map(last12.groupby("employee_id").absence_days.sum()).fillna(0)
    df["last_modified"] = (df[["grade_start_date", "hire_date", "exit_date"]].max(axis=1) + pd.to_timedelta(rng.integers(0, 6, len(df)), "D")).clip(upper=SNAPSHOT)
    return df


COLS = ["employee_id", "first_name", "last_name", "gender", "date_of_birth", "country_code", "legal_entity", "location",
        "org_unit", "job_family", "grade", "grade_start_date", "hire_date", "exit_date", "exit_reason", "employment_type",
        "employee_status", "fte", "weekly_hours", "standard_weekly_hours", "manager_id", "absence_days_l12m", "last_modified"]


def plant_errors(truth, absn):
    """Damage copies of the clean tables. Every error type has a matching rule in clean.py."""
    df = truth.copy()
    for c in ["date_of_birth", "grade_start_date", "hire_date", "exit_date", "last_modified"]:
        df[c] = df[c].dt.strftime("%Y-%m-%d").astype(object)
    for c in ["fte", "grade", "country_code", "job_family", "manager_id"]:
        df[c] = df[c].astype(object)
    df["grade"] = df.grade.map(lambda g: f"G{g:02d}")
    act, left = df.index[truth.exit_date.isna()], df.index[truth.exit_date.notna()]
    pool = lambda n, base=df.index: rng.choice(base, n, replace=False)

    variants = dict(DE=["DEU", "Germany", "D", "de", "GER"], FR=["FRA", "France", "fr", "F"], PL=["POL", "Poland", "Polska", "pl", "PL "],
                    ES=["ESP", "Spain", "España", "es", "SP"], NL=["NLD", "Netherlands", "Holland", "nl", "NED"])
    cc = rng.permutation(df.index)                       # disjoint groups, one country problem per row
    for i in cc[:330]:
        df.at[i, "country_code"] = str(rng.choice(variants[truth.at[i, "country_code"]]))
    for i in cc[330:350]:
        df.at[i, "country_code"] = None
    for i in cc[350:364]:
        df.at[i, "country_code"] = str(rng.choice([c for c in COUNTRIES if c != truth.at[i, "country_code"]]))
    mg = rng.permutation([i for i in act if truth.at[i, "manager_id"] != "TOP"])
    df.loc[mg[:85], "manager_id"] = None
    df.loc[mg[85:110], "manager_id"] = [str(x) for x in rng.integers(99000000, 99999999, 25)]   # unknown ID
    gone = truth.loc[left].query("employment_type != 'Contingent'").employee_id.to_numpy()
    df.loc[mg[110:140], "manager_id"] = rng.choice(gone, 30)                                      # manager has left
    df.loc[mg[140:148], "manager_id"] = df.loc[mg[140:148], "employee_id"]                        # self
    f = rng.permutation(df.index)
    df.loc[f[:45], "fte"] = [int(x * 100) for x in truth.loc[f[:45], "fte"]]
    df.loc[f[45:75], "fte"] = None
    g = rng.permutation(df.index)
    df.loc[g[:90], "grade"] = [str(rng.choice([f"g{x}", f"{x}", f"Grade {x}"])) for x in truth.loc[g[:90], "grade"]]
    df.loc[g[90:115], "grade"] = None
    for i in pool(70):
        df.at[i, "job_family"] = str(rng.choice([truth.at[i, "job_family"].upper(), truth.at[i, "job_family"] + " ", truth.at[i, "job_family"].replace("&", "and").lower()]))
    for i in pool(160):                                  # local date format
        df.at[i, "hire_date"] = truth.at[i, "hire_date"].strftime("%d/%m/%Y" if truth.at[i, "country_code"] in ("FR", "ES") else "%d.%m.%Y")
    ex = rng.permutation(left)
    df.loc[ex[:12], "exit_date"] = [(truth.at[i, "hire_date"] - pd.Timedelta(days=int(rng.integers(20, 400)))).strftime("%Y-%m-%d") for i in ex[:12]]
    df.loc[ex[12:36], "employee_status"] = "Active"
    df.loc[pool(14, act), "date_of_birth"] = "1900-01-01"
    df.loc[pool(18), "absence_days_l12m"] = 999

    exact = df.loc[pool(38)]
    conflict = df.loc[pool(24, act)].copy()              # outdated copy of the same person
    conflict["last_modified"] = (pd.to_datetime(conflict.last_modified) - pd.Timedelta(days=200)).dt.strftime("%Y-%m-%d")
    conflict["weekly_hours"] = conflict.standard_weekly_hours
    conflict["fte"] = 1.0
    conflict["manager_id"] = rng.choice(staff_ids(truth), len(conflict))
    raw = pd.concat([df, exact, conflict]).sample(frac=1, random_state=SEED)

    ab = absn.copy()
    ab["month_end"] = ab.month_end.dt.strftime("%Y-%m-%d")
    a = rng.permutation(ab.index)
    ab.loc[a[:22], "absence_days"] *= -1
    ab.loc[a[22:52], "absence_days"] = rng.integers(40, 300, 30)
    ab = pd.concat([ab, ab.loc[a[100:160]]]).sample(frac=1, random_state=SEED)
    return raw, ab


def staff_ids(truth):
    return truth[truth.exit_date.isna()].employee_id.to_numpy()


def main():
    for d in (RAW, REF, TRUTH, CLEAN):
        d.mkdir(parents=True, exist_ok=True)
    truth, absn, hist = simulate()
    truth = add_derived(truth, absn)[COLS]
    raw, ab = plant_errors(truth, absn)
    for d in (raw, ab, hist):
        d["data_label"] = "SYNTHETIC"
    raw.to_csv(RAW / "ec_employee_master_SYNTHETIC.csv", index=False, encoding="utf-8-sig")
    ab.to_csv(RAW / "ec_time_off_SYNTHETIC.csv", index=False, encoding="utf-8-sig")
    hist.to_csv(RAW / "ec_job_history_SYNTHETIC.csv", index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    truth.to_csv(TRUTH / "employee_truth_SYNTHETIC.csv", index=False, encoding="utf-8-sig")
    absn.to_csv(TRUTH / "time_off_truth_SYNTHETIC.csv", index=False, encoding="utf-8-sig")
    act = truth[truth.exit_date.isna()]
    print(f"generate: {len(truth)} people, {len(act)} active ({(act.employment_type != 'Contingent').sum()} own staff), {len(raw)} raw rows, {len(ab)} absence rows")


if __name__ == "__main__":
    main()
