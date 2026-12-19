"""Writes the Power BI semantic model as TMDL text files: tables, relationships, measures, roles."""
import json
import shutil
from pathlib import Path

HERE = Path(__file__).parent
SM = HERE / "HR_Analytics.SemanticModel"
DATA_FOLDER = r"C:\Users\Public\hr-workforce-analytics\data"      # default of the DataFolder parameter
S, I, D, T = "string", "int64", "double", "dateTime"
F = "fact_employee_month"

TABLES = {  # table: (csv, [(column, type)], hidden columns)
    "dim_country": ("clean/dim_country.csv", [("country_code", S), ("country", S), ("full_time_hours", D), ("retirement_age_men", I), ("retirement_age_women", I)], ["country_code"]),
    "dim_job_family": ("clean/dim_job_family.csv", [("job_family", S)], []),
    "dim_month": ("clean/dim_month.csv", [("month_end", T), ("month_index", I), ("month", S), ("year", I)], ["month_index"]),
    "dim_employee": ("clean/dim_employee.csv", [("employee_id", S), ("country_code", S), ("location", S), ("org_unit", S), ("job_family", S), ("grade", S), ("gender", S), ("age_band", S), ("employment_type", S)], ["country_code", "job_family"]),
    F: ("clean/fact_employee_month.csv", [("employee_id", S), ("month_end", T), ("headcount", I), ("fte_closing", D), ("hires", I), ("exits", I), ("voluntary_exits", I), ("exit_reason", S), ("scheduled_days", D), ("sick_days", D), ("sick_short", D), ("sick_long", D), ("work_accident", D), ("tig_closing", D), ("tig_band", S), ("tenure_band", S)],
        ["employee_id", "month_end", "headcount", "fte_closing", "hires", "exits", "voluntary_exits", "scheduled_days", "sick_days", "sick_short", "sick_long", "work_accident", "tig_closing"]),
    "kpi_variants": ("clean/kpi_variants.csv", [("kpi", S), ("country_code", S), ("definition_id", S), ("definition", S), ("rule", S), ("value", D)], ["value", "definition_id"]),
    "dq_scorecard": ("clean/dq_scorecard.csv", [("rule_id", S), ("dimension", S), ("rule", S), ("treatment", S), ("country_code", S), ("records_checked", I), ("issues_found", I), ("issues_fixed", I), ("issues_open", I)], ["country_code"]),
    "dq_issue_log": ("clean/dq_issue_log.csv", [("rule_id", S), ("employee_id", S), ("country_code", S), ("field", S), ("old_value", S), ("status", S)], ["country_code"]),
    "forecast_base": ("clean/forecast_base.csv", [("country_code", S), ("job_family", S), ("headcount_now", I), ("retire_by_y1", D), ("retire_by_y2", D), ("retire_by_y3", D), ("attrition_rate", D), ("hires_per_year", D), ("demand_growth", D)], ["country_code", "job_family"]),
    "insights": ("clean/insights.csv", [("insight_no", I), ("topic", S), ("headline", S), ("evidence", S), ("recommendation", S)], []),
    "security_user_country": ("reference/security_user_country.csv", [("upn", S), ("country_code", S)], ["upn", "country_code"]),
}
RELATIONS = [("dim_employee.country_code", "dim_country.country_code"), ("dim_employee.job_family", "dim_job_family.job_family"),
             (f"{F}.employee_id", "dim_employee.employee_id"), (f"{F}.month_end", "dim_month.month_end"),
             ("kpi_variants.country_code", "dim_country.country_code"), ("dq_scorecard.country_code", "dim_country.country_code"),
             ("dq_issue_log.country_code", "dim_country.country_code"), ("forecast_base.country_code", "dim_country.country_code"),
             ("forecast_base.job_family", "dim_job_family.job_family")]
CALC = {  # calculated tables: (DAX, [(column, type, format)])
    "forecast_year": ('DATATABLE("t", INTEGER, "Year", STRING, {{0, "Nov 2026"}, {1, "Nov 2027"}, {2, "Nov 2028"}, {3, "Nov 2029"}})', [("t", I, "0"), ("Year", S, None)]),
    "Hiring level": ("GENERATESERIES(0, 200, 10)", [("Hiring level", I, '0"%"')]),
    "Attrition change": ("GENERATESERIES(-5, 5, 1)", [("Attrition change", I, '+0" pts";-0" pts";0" pts"')]),
}


def closing(col):
    """Value at the last month in the current filter."""
    return f"VAR m = MAX(dim_month[month_index]) RETURN CALCULATE(SUM({F}[{col}]), REMOVEFILTERS(dim_month), dim_month[month_index] = m)"


def rolling(col):
    """Sum of the last 12 months; blank until 12 months exist."""
    return f"VAR m = MAX(dim_month[month_index]) RETURN IF(m >= 12, CALCULATE(SUM({F}[{col}]), REMOVEFILTERS(dim_month), dim_month[month_index] > m - 12 && dim_month[month_index] <= m))"


PTS = "VAR pts = SELECTEDVALUE('Attrition change'[Attrition change], 0) / 100\n"
A = "VAR a = MAX(0, forecast_base[attrition_rate] + pts)"
KEPT = "SWITCH(t, 0, 0, 1, (1 - a) ^ 0.5, 2, (1 - a) ^ 1.5 + (1 - a) ^ 0.5, 3, (1 - a) ^ 2.5 + (1 - a) ^ 1.5 + (1 - a) ^ 0.5)"
YEAR = "VAR t = MAX(forecast_year[t])\n"
SCOPE = ("VAR groupVisible = NOT ISEMPTY(FILTER(ALL(kpi_variants), kpi_variants[country_code] = \"GROUP\"))\n"
         "VAR c = SELECTEDVALUE(dim_country[country_code], IF(groupVisible, \"GROUP\", MAX(dim_country[country_code])))\n")
K, G, Q, P, N = "1 KPIs", "2 Governance", "3 Data quality", "4 Planning", "5 Insights"
MEASURES = [  # name, DAX, format, folder, description
    ("Headcount", closing("headcount"), "#,0", K, "Own employees (permanent, fixed-term, apprentice) employed at month-end. Contingent workers are not counted."),
    ("FTE", closing("fte_closing"), "#,0.0", K, "Sum of contract hours divided by local full-time hours, for everyone in Headcount."),
    ("Average headcount 12M", f"DIVIDE({rolling('headcount')}, 12)", "#,0.0", K, "Average of the last 12 month-end headcounts."),
    ("Exits 12M", rolling("exits"), "#,0", K, "All employees whose last day was in the last 12 months, whatever the reason."),
    ("Hires 12M", rolling("hires"), "#,0", K, "Employees hired in the last 12 months."),
    ("Turnover rate", "IF([Average headcount 12M] >= 10, DIVIDE([Exits 12M], [Average headcount 12M]))", "0.0%", K, "All exits in the last 12 months divided by average month-end headcount. Blank for groups under 10 people."),
    ("Voluntary turnover rate", f"IF([Average headcount 12M] >= 10, DIVIDE({rolling('voluntary_exits')}, [Average headcount 12M]))", "0.0%", K, "Resignations only, same denominator as Turnover rate."),
    ("Absence rate", f"VAR s = {rolling('sick_days')}\nVAR d = {rolling('scheduled_days')}\nRETURN IF([Average headcount 12M] >= 10, DIVIDE(s, d))", "0.0%", K, "Sickness and accident days divided by scheduled working days, last 12 months. Blank for groups under 10 people, because this is health data."),
    ("Time in grade (years)", f"DIVIDE({closing('tig_closing')}, [Headcount])", "0.0", K, "Mean years since the current grade started, for everyone in Headcount."),
    ("KPI value", SCOPE + "RETURN CALCULATE(SUM(kpi_variants[value]), REMOVEFILTERS(dim_country), kpi_variants[country_code] = c)", "#,0.0", G, "Value of one KPI under one definition, for the selected country or the group."),
    ("KPI value text", "VAR v = [KPI value]\nRETURN IF(NOT ISBLANK(v), SWITCH(SELECTEDVALUE(kpi_variants[kpi]), \"Headcount\", FORMAT(v, \"#,0\"), \"FTE\", FORMAT(v, \"#,0\"), \"Time in grade\", FORMAT(v, \"0.0\") & \" yrs\", FORMAT(v, \"0.0%\")))", None, G, "KPI value in its own unit."),
    ("Difference to standard", SCOPE + "VAR std = CALCULATE(SUM(kpi_variants[value]), REMOVEFILTERS(dim_country), REMOVEFILTERS(kpi_variants[definition], kpi_variants[rule], kpi_variants[definition_id]), kpi_variants[country_code] = c, kpi_variants[definition_id] = \"STD\")\nVAR v = [KPI value]\nRETURN IF(HASONEVALUE(kpi_variants[kpi]) && NOT ISBLANK(v), DIVIDE(v - std, std))", "+0%;-0%;0%", G, "How far a local definition moves the KPI from the group standard."),
    ("Issues found", "SUM(dq_scorecard[issues_found])", "#,0", Q, "Data-quality issues found by all rules."),
    ("Issues fixed", "SUM(dq_scorecard[issues_fixed])", "#,0", Q, "Issues repaired by a rule, with proof from another field."),
    ("Issues open", "SUM(dq_scorecard[issues_open])", "#,0", Q, "Issues that need a decision from local HR."),
    ("Employees in file", "CALCULATE(SUM(dq_scorecard[records_checked]), dq_scorecard[rule_id] = \"U1\") - CALCULATE(SUM(dq_scorecard[issues_found]), dq_scorecard[rule_id] IN {\"U1\", \"U2\"})", "#,0", Q, "Distinct employees in the raw extract, leavers and contingent workers included."),
    ("Error-free employees before", "1 - DIVIDE(DISTINCTCOUNT(dq_issue_log[employee_id]), [Employees in file])", "0.0%", Q, "Share of employees without any issue in the raw extract."),
    ("Error-free employees after", "1 - DIVIDE(CALCULATE(DISTINCTCOUNT(dq_issue_log[employee_id]), dq_issue_log[status] = \"Open\"), [Employees in file])", "0.0%", Q, "Share of employees without an open issue after cleaning."),
    ("Headcount today", "SUM(forecast_base[headcount_now])", "#,0", P, "Own employees at 30 November 2026."),
    ("Staff remaining", YEAR + PTS + f"RETURN SUMX(forecast_base, {A} VAR r = SWITCH(t, 0, 0, 1, forecast_base[retire_by_y1], 2, forecast_base[retire_by_y2], 3, forecast_base[retire_by_y3]) RETURN (forecast_base[headcount_now] - r) * (1 - a) ^ t)", "#,0", P, "Today's staff still employed after retirements and attrition."),
    ("New hires remaining", YEAR + PTS + f"VAR hiring = SELECTEDVALUE('Hiring level'[Hiring level], 100) / 100\nRETURN SUMX(forecast_base, {A} RETURN forecast_base[hires_per_year] * hiring * {KEPT})", "#,0", P, "Future hires still employed. Hiring level 100% repeats the last 12 months."),
    ("Available headcount", "[Staff remaining] + [New hires remaining]", "#,0", P, "Staff remaining plus new hires remaining."),
    ("Needed headcount", YEAR + "RETURN SUMX(forecast_base, forecast_base[headcount_now] * (1 + forecast_base[demand_growth]) ^ t)", "#,0", P, "Headcount the business plan asks for."),
    ("Headcount gap", "[Needed headcount] - [Available headcount]", "+#,0;-#,0;0", P, "Positive = people missing. Negative = more people than the plan needs."),
    ("Extra hires per year", YEAR + PTS + f"VAR keep = DIVIDE(SUMX(forecast_base, {A} RETURN forecast_base[headcount_now] * {KEPT}), [Headcount today])\nRETURN DIVIDE([Headcount gap], keep)", "+#,0;-#,0;0", P, "Change in yearly hires, on top of the chosen hiring level, that closes the gap."),
    ("Retirements by 2029", "SUM(forecast_base[retire_by_y3])", "#,0", P, "Staff who reach the planning retirement age by November 2029."),
    ("Planned attrition rate", PTS + "RETURN DIVIDE(SUMX(forecast_base, forecast_base[headcount_now] * MAX(0, forecast_base[attrition_rate] + pts)), [Headcount today])", "0.0%", P, "Yearly attrition without retirements, after the what-if change."),
    ("Insight access", "IF(ISEMPTY(insights), \"Group findings are visible to Group HR only.\", \"Findings for the whole group, December 2025 to November 2026\")", None, N, "Message shown when row-level security hides the group findings."),
    ("Data scope", "\"SYNTHETIC DATA  |  You see: \" & IF(COUNTROWS(dim_country) = 5, \"all countries\", CONCATENATEX(VALUES(dim_country[country]), dim_country[country], \", \", dim_country[country]))", None, N, "Shows the data label and the countries the user may see."),
]


def quote(n):
    return n if n.replace("_", "").isalnum() else f"'{n}'"


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def csv_table(name, csv, cols, hidden):
    m_type = {S: "type text", I: "Int64.Type", D: "type number", T: "type date"}
    o = f"table {name}\n" + ("\tisHidden\n" if name == "security_user_country" else "") + "\n"
    for c, t in cols:
        o += f"\tcolumn {c}\n\t\tdataType: {t}\n" + ("\t\tisHidden\n" if c in hidden else "") + ("\t\tformatString: dd/MM/yyyy\n" if t == T else "")
        o += f"\t\tsummarizeBy: none\n\t\tsourceColumn: {c}\n" + ("\t\tsortByColumn: month_index\n" if c == "month" else "") + "\n"
    path, ind = csv.replace("/", "\\"), "\t\t\t\t"
    types = ", ".join(f'{{"{c}", {m_type[t]}}}' for c, t in cols)
    keep = ", ".join(f'"{c}"' for c, _ in cols)
    return o + (f"\tpartition {name} = m\n\t\tmode: import\n\t\tsource =\n{ind}let\n"
                f'{ind}    Source = Csv.Document(File.Contents(DataFolder & "\\{path}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),\n'
                f"{ind}    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),\n{ind}    Columns = Table.SelectColumns(Headers, {{{keep}}}),\n"
                f'{ind}    Typed = Table.TransformColumnTypes(Columns, {{{types}}}, "en-US")\n{ind}in\n{ind}    Typed\n')


def calc_table(name, dax, cols):
    o = f"table {quote(name)}\n\n"
    for c, t, fmt in cols:
        o += f"\tcolumn {quote(c)}\n\t\tdataType: {t}\n" + (f"\t\tformatString: {fmt}\n" if fmt else "")
        o += "\t\tsummarizeBy: none\n\t\tsourceColumn: " + ("[Value]" if c == name else f"[{c}]") + "\n" + ("\t\tsortByColumn: t\n" if c == "Year" else "")
        o += ("\n\t\textendedProperty ParameterMetadata =\n\t\t\t\t{\n\t\t\t\t  \"version\": 0\n\t\t\t\t}\n" if c == name else "") + "\n"
    return o + f"\tpartition {quote(name)} = calculated\n\t\tmode: import\n\t\tsource = {dax}\n"


def build():
    shutil.rmtree(SM, ignore_errors=True)
    fabric = "https://developer.microsoft.com/json-schemas/fabric/"
    put(HERE / "HR_Analytics.pbip", json.dumps({"$schema": fabric + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0", "artifacts": [{"report": {"path": "HR_Analytics.Report"}}], "settings": {"enableAutoRecovery": True}}, indent=2))
    put(SM / "definition.pbism", json.dumps({"$schema": fabric + "item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {}}, indent=2))
    d = SM / "definition"
    put(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n\n")
    put(d / "model.tmdl", "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n\tsourceQueryCulture: en-US\n\n"
        "annotation __PBI_TimeIntelligenceEnabled = 0\n\n" + "\n".join(f"ref table {quote(n)}" for n in [*TABLES, *CALC, "_Measures"]) + "\n\nref role 'Country HR'\nref role 'Group HR'\n")
    put(d / "expressions.tmdl", f'/// Folder that holds the project\'s data directory. Change it before a refresh.\nexpression DataFolder = "{DATA_FOLDER}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n')
    put(d / "relationships.tmdl", "".join(f"relationship rel_{n:02d}\n\tfromColumn: {a}\n\ttoColumn: {b}\n\n" for n, (a, b) in enumerate(RELATIONS, 1)))
    for name, (csv, cols, hidden) in TABLES.items():
        put(d / "tables" / f"{name}.tmdl", csv_table(name, csv, cols, hidden))
    for name, (dax, cols) in CALC.items():
        put(d / "tables" / f"{name}.tmdl", calc_table(name, dax, cols))
    o = "table _Measures\n\n"
    for n, dax, fmt, folder, desc in MEASURES:
        o += f"\t/// {desc}\n\tmeasure {quote(n)} =\n" + "".join(f"\t\t\t{line}\n" for line in dax.split("\n")) + (f"\t\tformatString: {fmt}\n" if fmt else "") + f"\t\tdisplayFolder: {folder}\n\n"
    o += '\tcolumn x\n\t\tdataType: int64\n\t\tisHidden\n\t\tsummarizeBy: none\n\t\tsourceColumn: [x]\n\n\tpartition _Measures = calculated\n\t\tmode: import\n\t\tsource = DATATABLE("x", INTEGER, {{1}})\n'
    put(d / "tables" / "_Measures.tmdl", o)
    put(d / "roles" / "Country HR.tmdl", "/// Sees only the countries listed for the signed-in user in security_user_country.\nrole 'Country HR'\n\tmodelPermission: read\n\n"
        "\ttablePermission dim_country = dim_country[country_code] IN SELECTCOLUMNS(FILTER(security_user_country, security_user_country[upn] = USERPRINCIPALNAME()), \"c\", security_user_country[country_code])\n\n"
        "\ttablePermission insights = FALSE()\n\n\ttablePermission security_user_country = security_user_country[upn] = USERPRINCIPALNAME()\n")
    put(d / "roles" / "Group HR.tmdl", "/// Sees every country.\nrole 'Group HR'\n\tmodelPermission: read\n")
