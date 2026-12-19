# KPI definition sheet

Valid for all five countries. Reporting date: last day of the month. Version 1.0, synthetic data.

| KPI | One formula | What counts | What does not count |
|---|---|---|---|
| **Headcount** | Number of own employees employed at month-end | Permanent, fixed-term, apprentices, people on leave | Contingent workers; people whose last day is in the month |
| **FTE** | Sum of (weekly contract hours ÷ local full-time hours) at month-end | Everyone in Headcount | Overtime |
| **Turnover rate** | Exits in the last 12 months ÷ average of the 12 month-end headcounts | Every exit reason, including retirement and contract end | Contingent assignments that end |
| **Absence rate** | Sickness and accident days in the last 12 months ÷ scheduled working days in the same period | Short-term and long-term sickness, work accidents, in full-day equivalents | Holiday, parental leave, other paid leave |
| **Time in grade** | Average years between the start of the current grade and month-end | Everyone in Headcount | Earlier grades |

**Scheduled working days** = weekdays minus national public holidays, only while employed, multiplied by FTE.
**Full-time hours per week:** Germany 37.5, France 35, Poland 40, Spain 40, Netherlands 38.

## Why one definition matters

The same people, the same 12 months, six definitions. The local rules are invented for this project, but each one is a choice that HR teams do make.

| KPI (whole group) | Group standard | Germany's rule | France's rule | Poland's rule | Spain's rule | Netherlands' rule |
|---|---:|---:|---:|---:|---:|---:|
| Headcount | 2,963 | 2,927 | 3,081 | 2,989 | 2,956 | 2,799 |
| FTE | 2,790 | 2,778 | 2,902 | 2,963 | 2,651 | 2,786 |
| Turnover rate | 11.0% | 8.0% | 11.3% | 13.5% | 9.9% | 11.1% |
| Absence rate | 5.9% | 4.1% | 6.7% | 3.7% | 6.4% | 5.6% |
| Time in grade (years) | 3.1 | 9.2 | 2.7 | 2.7 | 3.9 | 3.1 |

**What this means:** group turnover is 8.0% or 13.5% depending only on the rule. A country could look better or worse than its neighbour without any real difference between them.

| Country | Rule for turnover | Rule for absence |
|---|---|---|
| Germany | Resignations only | Divides by calendar days |
| France | (Hires + exits) ÷ 2 ÷ opening headcount | Adds parental and other paid leave |
| Poland | Adds contingent assignments ending, divides by closing headcount | Short-term sickness only |
| Spain | Leaves out retirements and contract ends | Divides by a flat 220 days per head |
| Netherlands | FTE-weighted exits ÷ average FTE | Leaves out accidents, ignores part-time in the denominator |

All rules, for every KPI and country, are on the *KPI governance* page of the report and in [`data/clean/kpi_variants.csv`](../data/clean/kpi_variants.csv).

## How the standard is kept

1. The formula is written once, as a Power BI measure with a description. Every page uses that measure.
2. Python calculates the same KPIs independently. The two results match for the group and for each country.
3. A country that needs a local figure, for example for a legal report, publishes it under a different name.
4. Turnover and absence stay blank for groups with an average of fewer than 10 people. Absence is health data.
