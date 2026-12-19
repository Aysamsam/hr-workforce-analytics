"""Shared settings: countries, job families, reporting period and planning assumptions.

Everything in this project is SYNTHETIC. "Norvia Group" does not exist.
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, REF, TRUTH, CLEAN = (ROOT / "data" / d for d in ("raw", "reference", "truth", "clean"))

SEED = 42
SNAPSHOT = pd.Timestamp("2026-11-30")          # last closed month
MONTHS = pd.date_range("2023-12-31", SNAPSHOT, freq="ME")   # 36 month-ends

# ret = planning retirement age (men, women). Simplified: real rules depend on birth
# year and contribution history, so local HR must confirm them before real use.
COUNTRIES = {
    "DE": dict(name="Germany",     n=1130, hours=37.5, ret=(67, 67), locale="de_DE", sites=["Munich", "Leipzig"],     entity="Norvia Deutschland GmbH"),
    "FR": dict(name="France",      n=510,  hours=35.0, ret=(64, 64), locale="fr_FR", sites=["Lyon", "Lille"],         entity="Norvia France SAS"),
    "PL": dict(name="Poland",      n=640,  hours=40.0, ret=(65, 60), locale="pl_PL", sites=["Kraków", "Wrocław"],     entity="Norvia Polska Sp. z o.o."),
    "ES": dict(name="Spain",       n=430,  hours=40.0, ret=(67, 67), locale="es_ES", sites=["Barcelona", "Valencia"], entity="Norvia España S.A."),
    "NL": dict(name="Netherlands", n=290,  hours=38.0, ret=(67, 67), locale="nl_NL", sites=["Eindhoven", "Utrecht"],  entity="Norvia Nederland B.V."),
}
SITE_COUNTRY = {s: c for c, v in COUNTRIES.items() for s in v["sites"]}
ENTITY_COUNTRY = {v["entity"]: c for c, v in COUNTRIES.items()}

FAMILIES = ["Operations", "Supply Chain", "Engineering", "IT & Digital",
            "Sales & Marketing", "Customer Service", "Finance & Admin", "Human Resources"]
FAMILY_CODE = dict(zip(FAMILIES, ["OPS", "SCM", "ENG", "ITD", "SAL", "CUS", "FIN", "HRM"]))

# Planning assumption: yearly change in headcount the business needs.
DEMAND_GROWTH = dict(zip(FAMILIES, [-0.01, 0.00, 0.01, 0.05, 0.00, 0.01, 0.00, 0.00]))

SICK = ["SICK_SHORT", "SICK_LONG", "WORK_ACCIDENT"]   # counts in the standard absence rate
EMPLOYEE_TYPES = ["Permanent", "Fixed-term", "Apprentice"]  # standard headcount scope (no contingent)


def holidays_for(country: str) -> list:
    import holidays
    return sorted(holidays.country_holidays(country, years=range(2023, 2027)).keys())
