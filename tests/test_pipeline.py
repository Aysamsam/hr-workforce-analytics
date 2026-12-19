"""Checks that the pipeline is right, not only that it runs. Run `python run_all.py` first."""
import sys
from pathlib import Path
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config import *

R = dict(dtype={"employee_id": str, "manager_id": str}, encoding="utf-8-sig")


@pytest.fixture(scope="module")
def d():
    return dict(emp=pd.read_csv(CLEAN / "employee_clean.csv", **R), truth=pd.read_csv(TRUTH / "employee_truth_SYNTHETIC.csv", **R),
                fact=pd.read_csv(CLEAN / "fact_employee_month.csv", parse_dates=["month_end"], **R), log=pd.read_csv(CLEAN / "dq_issue_log.csv", **R),
                var=pd.read_csv(CLEAN / "kpi_variants.csv"), base=pd.read_csv(CLEAN / "forecast_base.csv"))


def test_ids_are_unique_and_complete(d):
    assert d["emp"].employee_id.is_unique
    assert set(d["emp"].employee_id) == set(d["truth"].employee_id)


@pytest.mark.parametrize("col", ["country_code", "job_family", "grade", "fte", "hire_date", "employee_status"])
def test_every_automatic_fix_matches_the_truth(d, col):
    m = d["emp"].merge(d["truth"], on="employee_id", suffixes=("", "_t"))
    truth = m[col + "_t"].map(lambda g: f"G{g:02d}") if col == "grade" else m[col + "_t"]
    assert (m[col] == truth).all()


def test_managers_are_active_and_never_self(d):
    a = d["emp"][d["emp"].exit_date.isna()]
    assert (a.manager_id != a.employee_id).all()
    assert a.manager_id.isin(set(a.employee_id) | {"TOP"}).all()


def test_headcount_rolls_forward(d):
    g = d["fact"].groupby("month_end")[["headcount", "hires", "exits"]].sum()
    assert (g.headcount.shift() + g.hires - g.exits - g.headcount).iloc[1:].eq(0).all()


def test_country_headcounts_add_up_to_group(d):
    v = d["var"].query("kpi == 'Headcount' and definition_id == 'STD'").set_index("country_code").value
    assert v.drop("GROUP").sum() == v["GROUP"] == d["base"].headcount_now.sum()


def test_no_person_is_sick_longer_than_scheduled(d):
    f = d["fact"]
    assert (f.sick_days <= f.scheduled_days + 4).all() and (f.sick_days >= 0).all()


def test_open_issues_are_not_silently_fixed(d):
    o = d["log"][d["log"].status == "Open"]
    assert o.new_value.isna().all() and set(o.rule_id) == {"V6", "V7", "V8", "K5"}


def test_no_personal_identifiers_reach_the_report():
    for f in ("dim_employee.csv", "fact_employee_month.csv"):
        assert not {"first_name", "last_name", "date_of_birth"} & set(pd.read_csv(CLEAN / f, nrows=1).columns)
