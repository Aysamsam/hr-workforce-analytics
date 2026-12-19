# HR workforce analytics: five countries, one set of KPIs

An HR reporting project for a fictional company with about 3,000 employees in Germany, France, Poland, Spain and the Netherlands. It starts with a messy HR master data extract and ends with a Power BI report and four recommendations for HR leadership.

> **All data is synthetic.** The people, the company ("Norvia Group") and the user names do not exist. The patterns in the data were built in on purpose, so the findings show the method, not facts about a real company.

![Walkthrough of the report](screenshots/walkthrough.gif)

The full two-minute walkthrough, with captions and no sound: [screenshots/walkthrough.mp4](screenshots/walkthrough.mp4)

## What is in it

| Part | Result | Where |
|---|---|---|
| KPI governance | One formula for each of five KPIs. With local rules, group turnover would be anything from 8.0% to 13.5%; the standard says 11.0% | [KPI definition sheet](docs/kpi_definitions.md) |
| Data quality | 21 checks found 1,174 issues: 1,096 fixed, 78 left open for local HR | [`src/clean.py`](src/clean.py) |
| Power BI report | Six pages, drill-down to team level, drill through to a country page, row-level security | [`powerbi/HR_Analytics.pbix`](powerbi/HR_Analytics.pbix) |
| Workforce planning | Three-year forecast by job family with sliders for hiring and attrition | [`src/forecast.py`](src/forecast.py) |
| Findings | Four findings, each with evidence and a recommendation | [Findings](docs/insights.md) |

## The report

| | |
|---|---|
| ![HR overview](screenshots/1_overview.png) | ![Country detail, drilled through to Germany](screenshots/2_country_detail_germany.png) |
| ![KPI governance](screenshots/3_kpi_governance.png) | ![Data quality scorecard](screenshots/4_data_quality.png) |
| ![Workforce planning](screenshots/5_workforce_planning.png) | ![Findings for HR leadership](screenshots/6_findings.png) |

**Row-level security.** This is the overview as a Polish HR user sees it: 627 people instead of 2,963.

![Report viewed as the Polish HR user](screenshots/7_row_level_security_poland.png)

## Decisions and reasons

**Data**
- The generator simulates 36 months of hires, exits, promotions and absence. Headcount therefore always equals the month before, plus hires, minus exits. A random table would not have that property.
- Field names follow the style of SuccessFactors Employee Central. The files are not an export from that system.
- The error-free data is kept in `data/truth`. The cleaning code never reads it; only the tests do.

**Cleaning**
- A value is fixed only when another field proves the right answer. Example: FTE "80" becomes 0.8 because the weekly hours say the same.
- Anything that would need a guess stays open and goes on a worklist for local HR. Employees whose exit date is before their hire date are left out of reporting until someone confirms the date.
- A missing or invalid manager is replaced by the head of the team and marked as interim. This is a workaround, not a proven value.

**KPIs**
- Turnover counts every exit reason. Resignations have their own measure, so nobody has to change the main one.
- Absence is divided by scheduled working days, with national holidays and part-time taken into account. Dividing by calendar days makes absence look lower than it is.

**Security and privacy**
- A table links each user to one or more countries. Giving someone access means adding a row, not editing the report. A user who is not in the table sees nothing.
- Names and birth dates never reach the report; it only holds age bands. Turnover and absence are blank for groups of fewer than 10 people.
- Row-level security in Power BI resembles role-based permissions in SuccessFactors, but it covers only who sees which rows. It does not control who may edit a field.

**Forecast**
- Staff left = (headcount today − people reaching retirement age) × (1 − attrition) per year. Retirement comes from birth dates and is left out of attrition, so nobody is counted twice.
- Small teams have unstable attrition rates, so each rate is blended with the group rate for the same job family.
- Tested on the past: from data up to November 2025, the method predicted how many of those employees would still be there in November 2026. It was 0.3% off in total, and up to 5.6% off for a single job family.

## Limits

- The demand plan (for example +5% IT staff a year) is an assumption in `src/config.py`. The gap depends on it directly.
- Retirement ages are simplified to one per country (two for Poland). Real rules depend on birth year and contributions.
- Country, team and FTE are treated as constant over the 36 months. A real system would use the full job history.
- Row-level security was tested in Power BI Desktop, not in the Power BI service.

## Run it

You need Python 3.12 and, for the report, Power BI Desktop on Windows.

```
pip install -r requirements.txt
python run_all.py
python -m pytest
```

To look at the report, open `powerbi/HR_Analytics.pbix`; the data is inside. To refresh it, go to **Transform data > Edit parameters** and set `DataFolder` to your local `data` folder.

To test the security, go to **Modeling > View as**, tick **Other user** and **Country HR**, and enter `hr.pl@example.com`. The other test users are in `data/reference/security_user_country.csv`.

The model and the report pages are also stored as text in `powerbi/`, so changes can be reviewed in Git. `powerbi/build_pbip.py` writes those files.

## Folders

```
src/        generator, cleaning, KPIs, forecast, findings
tests/      checks against the error-free data
data/       raw extract, cleaned tables, reference tables, error-free data for the tests
powerbi/    the .pbix file, the same report as text, and the script that builds it
docs/       KPI definition sheet, findings
```
