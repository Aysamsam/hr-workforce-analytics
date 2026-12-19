"""Writes the Power BI project: semantic model (build_model.py) and six report pages in PBIR format.

Why code: every measure, role and visual can be reviewed in a Git diff. After running this,
open HR_Analytics.pbip in Power BI Desktop, refresh, and save as HR_Analytics.pbix.
"""
import json
import shutil

import build_model
from build_model import HERE, F, put

RP = HERE / "HR_Analytics.Report"
BLUE, INK, MUTED, GRID, BG = "#257de0", "#191919", "#666666", "#e6e6e6", "#f5f6f8"
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SCH = "https://developer.microsoft.com/json-schemas/fabric/item/report/"


def lit(v):
    s = ("true" if v else "false") if isinstance(v, bool) else f"{v}D" if isinstance(v, (int, float)) else "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def color(h):
    return {"solid": {"color": lit(h)}}


def props(**k):
    return [{"properties": k}]


def field(ref):
    """'[Measure]' or 'table.column'"""
    if ref.startswith("["):
        return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": ref[1:-1]}}
    t, c = ref.split(".")
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def proj(ref, label=None):
    p = {"field": field(ref), "queryRef": "_Measures." + ref[1:-1] if ref.startswith("[") else ref, "nativeQueryRef": label or ref.strip("[]").split(".")[-1]}
    if label:
        p["displayName"] = label
    return p


def where(ref, value, exclude=False):
    t, c = ref.split(".")
    cond = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": c}}], "Values": [[{"Literal": {"Value": f"'{v}'"}}] for v in ([value] if isinstance(value, str) else value)]}}
    return [{"name": f"flt_{c}", "field": field(ref), "type": "Categorical",
             "filter": {"Version": 2, "From": [{"Name": "f", "Entity": t, "Type": 0}], "Where": [{"Condition": {"Not": {"Expression": cond}} if exclude else cond}]}}]


class Page:
    def __init__(self, name, title, subtitle, drill=None, ignore=()):
        self.name, self.n = name, 0
        self.dir = RP / "definition" / "pages" / name
        j = {"$schema": SCH + "definition/page/2.0.0/schema.json", "name": name, "displayName": title, "displayOption": "FitToPage", "height": 720, "width": 1280,
             "objects": {"background": props(color=color(BG), transparency=lit(0))}}
        if ignore:                                   # (slicer, visual) pairs where the slicer must not filter the visual
            j["visualInteractions"] = [{"source": f"{name}_{a:02d}", "target": f"{name}_{b:02d}", "type": "NoFilter"} for a, b in ignore]
        if drill:
            j["filterConfig"] = {"filters": [{"name": "DrillCountry", "field": field(drill), "type": "Categorical", "howCreated": "Drillthrough"}]}
            j["pageBinding"] = {"name": "CountryDrillthrough", "type": "Drillthrough", "parameters": [{"name": "Param_DrillCountry", "boundFilter": "DrillCountry", "fieldExpr": field(drill)}]}
        put(self.dir / "page.json", json.dumps(j, indent=2))
        self.text(24, 8, 800, 64, [[(title, 20, True, INK)], [(subtitle, 10.5, False, MUTED)]])
        self.add("card", 836, 14, 420, 30, {"Values": ["[Data scope]"]}, dict(labels=props(fontSize=lit(9), color=color(MUTED)), categoryLabels=props(show=lit(False))), plain=True)

    def add(self, vtype, x, y, w, h, roles=None, objects=None, title=None, plain=False, sort=None, filters=None, sub=None):
        self.n += 1
        name = f"{self.name}_{self.n:02d}"
        v = {"visualType": vtype, "drillFilterOtherVisuals": True, "objects": objects or {}}
        if roles:
            v["query"] = {"queryState": {r: {"projections": [proj(*p) if isinstance(p, tuple) else proj(p) for p in ps]} for r, ps in roles.items()}}
            if sort:
                v["query"]["sortDefinition"] = {"sort": [{"field": field(sort[0]), "direction": sort[1]}], "isDefaultSort": False}
        c = {"title": props(show=lit(True), text=lit(title), fontSize=lit(11), bold=lit(True), fontColor=color(INK)) if title else props(show=lit(False))}
        if sub:
            c["subTitle"] = props(show=lit(True), text=lit(sub), fontSize=lit(9), fontColor=color(MUTED))
        c["background"] = props(show=lit(not plain), color=color("#ffffff"), transparency=lit(0))
        c["border"] = props(show=lit(not plain), color=color(GRID), radius=lit(6))
        c["visualHeader"] = props(show=lit(not plain))
        v["visualContainerObjects"] = c
        j = {"$schema": SCH + "definition/visualContainer/2.0.0/schema.json", "name": name, "position": dict(x=x, y=y, z=self.n * 100, width=w, height=h, tabOrder=self.n * 100), "visual": v}
        if filters:
            j["filterConfig"] = {"filters": filters}
        put(self.dir / "visuals" / name / "visual.json", json.dumps(j, indent=2, ensure_ascii=False))

    def text(self, x, y, w, h, paras, plain=True):
        ps = [{"textRuns": [{"value": t, "textStyle": {"fontSize": f"{s}pt", "fontWeight": "bold" if b else "normal", "color": c}} for t, s, b, c in runs]} for runs in paras]
        self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": ps}}]}, plain=plain)

    def cards(self, y, items, h=74):
        for i, (measure, label) in enumerate(items):
            self.add("card", 24 + i * 248, y, 240, h, {"Values": [(measure, label)]},
                     dict(labels=props(fontSize=lit(22), color=color(INK), labelDisplayUnits=lit(1)), categoryLabels=props(show=lit(True), fontSize=lit(9.5), color=color(MUTED))))

    def bar(self, x, y, w, h, cat, val, title, filters=None, sub=None, sort=None):
        ob = dict(dataPoint=props(defaultColor=color(BLUE)), labels=props(show=lit(True), fontSize=lit(9), color=color(INK), labelDisplayUnits=lit(1)), legend=props(show=lit(False)),
                  valueAxis=props(show=lit(False), gridlineShow=lit(False)),
                  categoryAxis=props(show=lit(True), showAxisTitle=lit(False), fontSize=lit(9), labelColor=color(MUTED), innerPadding=lit(35), maxMarginFactor=lit(45)))
        self.add("clusteredBarChart", x, y, w, h, {"Category": [cat], "Y": [val]}, ob, title, sort=sort or (val, "Descending"), filters=filters, sub=sub)

    def line(self, x, y, w, h, cat, vals, title, series=None, sub=None):
        roles = {"Category": [cat], "Y": vals}
        if series:
            roles["Series"] = [series]
            points = [{"properties": {"fill": color(k)}, "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": field(series), "Right": {"Literal": {"Value": f"'{n}'"}}}}}]}}
                      for n, k in zip(["Germany", "France", "Poland", "Spain", "Netherlands"], PALETTE)]
        else:
            points = [{"properties": {"fill": color(k)}, "selector": {"metadata": "_Measures." + v[0][1:-1]}} for v, k in zip(vals, PALETTE)]
        ob = dict(dataPoint=points, legend=props(show=lit(True), position=lit("Top"), fontSize=lit(9), labelColor=color(MUTED), showTitle=lit(False)),
                  lineStyles=props(strokeWidth=lit(2), showMarker=lit(not series)), labels=props(show=lit(not series), fontSize=lit(9), labelDisplayUnits=lit(1)),
                  valueAxis=props(showAxisTitle=lit(False), fontSize=lit(9), labelColor=color(MUTED), gridlineColor=color(GRID)),
                  categoryAxis=props(showAxisTitle=lit(False), fontSize=lit(9), labelColor=color(MUTED)))
        self.add("lineChart", x, y, w, h, roles, ob, title, sub=sub)

    def table(self, x, y, w, h, cols, title, matrix=None, font=9, sort=None, widths=None, filters=None, sub=None, total=True):
        ob = dict(grid=props(gridHorizontal=lit(True), gridHorizontalColor=color(GRID), gridVertical=lit(False), rowPadding=lit(3), outlineColor=color(GRID)),
                  columnHeaders=props(fontSize=lit(font), bold=lit(True), fontColor=color(INK), backColor=color("#ffffff"), wordWrap=lit(True)),
                  values=props(fontSize=lit(font), fontColorPrimary=color(INK), fontColorSecondary=color(INK), backColorPrimary=color("#ffffff"), backColorSecondary=color("#ffffff"), wordWrap=lit(True)))
        if widths:
            ob["columnWidth"] = [{"properties": {"value": lit(v)}, "selector": {"metadata": k}} for k, v in widths.items()]
            ob["columnHeaders"][0]["properties"]["autoSizeColumnWidth"] = lit(False)
        if matrix:
            ob["rowHeaders"] = props(fontSize=lit(font), fontColor=color(INK), stepped=lit(True), showExpandCollapseButtons=lit(True), wordWrap=lit(True))
            ob["subTotals"] = props(rowSubtotals=lit(total), columnSubtotals=lit(False))
            self.add("pivotTable", x, y, w, h, {"Rows": matrix, "Values": cols}, ob, title, sort=sort, filters=filters, sub=sub)
        else:
            ob["total"] = props(totals=lit(total))
            self.add("tableEx", x, y, w, h, {"Values": cols}, ob, title, sort=sort, filters=filters, sub=sub)

    def slicer(self, x, y, w, h, ref, label, mode="Dropdown", default=None, single=False):
        ob = dict(data=props(mode=lit(mode)), header=props(show=lit(True), text=lit(label), textSize=lit(9), fontColor=color(MUTED)), items=props(textSize=lit(9), fontColor=color(INK)))
        if single:
            ob["selection"] = props(strictSingleSelect=lit(True))
        if default is not None:
            if mode == "Single":
                ob["data"] = props(mode=lit(mode), numericStart=lit(default))      # the slider position Power BI itself writes
            t, c = ref.split(".")
            col = {"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": c}}
            v = {"Literal": {"Value": f"{default}D" if isinstance(default, int) else f"'{default}'"}}
            cond = {"Comparison": {"ComparisonKind": 0, "Left": col, "Right": v}} if mode == "Single" else {"In": {"Expressions": [col], "Values": [[v]]}}
            ob["general"] = [{"properties": {"filter": {"filter": {"Version": 2, "From": [{"Name": "s", "Entity": t, "Type": 0}], "Where": [{"Condition": cond}]}}}}]
        self.add("slicer", x, y, w, h, {"Values": [ref]}, ob)


def shell():
    shutil.rmtree(RP, ignore_errors=True)
    ver, d = {"visual": "2.0.0", "report": "3.0.0", "page": "2.0.0"}, RP / "definition"
    put(RP / "definition.pbir", json.dumps({"$schema": SCH + "definitionProperties/2.0.0/schema.json", "version": "4.0", "datasetReference": {"byPath": {"path": "../HR_Analytics.SemanticModel"}}}, indent=2))
    put(d / "version.json", json.dumps({"$schema": SCH + "definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}, indent=2))
    put(d / "report.json", json.dumps({"$schema": SCH + "definition/report/3.0.0/schema.json", "themeCollection": {"customTheme": {"name": "HR_Theme.json", "reportVersionAtImport": ver, "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "HR_Theme.json", "path": "HR_Theme.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}}, indent=2))
    put(RP / "StaticResources" / "RegisteredResources" / "HR_Theme.json", json.dumps({"name": "HR_Theme", "dataColors": PALETTE, "foreground": INK, "background": "#FFFFFF", "tableAccent": BLUE,
        "textClasses": {"label": {"fontFace": "Segoe UI", "color": INK}, "title": {"fontFace": "Segoe UI Semibold", "color": INK}, "callout": {"fontFace": "Segoe UI Semibold", "color": INK}}}, indent=2))
    put(d / "pages" / "pages.json", json.dumps({"$schema": SCH + "definition/pagesMetadata/1.0.0/schema.json", "pageOrder": ["overview", "country", "governance", "quality", "planning", "insight"], "activePageName": "overview"}, indent=2))


def pages():
    kpis = [("[Headcount]", "Headcount"), ("[FTE]", "FTE"), ("[Turnover rate]", "Turnover, last 12 months"), ("[Absence rate]", "Absence rate, last 12 months"), ("[Time in grade (years)]", "Time in grade, years")]
    country, family, month = "dim_country.country", "dim_job_family.job_family", "dim_month.month_end"

    p = Page("overview", "HR overview", "Open a country with + in the table. Right-click a country and choose Drill through for its detail page.")
    for i, (r, l) in enumerate([("dim_month.month", "Reporting month (latest if empty)"), (country, "Country"), (family, "Job family")]):
        p.slicer(24 + i * 414, 78, 404, 58, r, l)
    p.cards(146, kpis)
    p.bar(24, 230, 300, 226, country, "[Turnover rate]", "Turnover by country", sub="Last 12 months")
    p.bar(24, 466, 300, 238, country, "[Absence rate]", "Absence rate by country", sub="Last 12 months")
    p.line(334, 230, 400, 226, month, ["[Turnover rate]"], "Turnover trend", series=country, sub="Rolling 12 months")
    p.line(334, 466, 400, 238, month, ["[Absence rate]"], "Absence trend", series=country, sub="Rolling 12 months")
    p.table(744, 230, 512, 474, ["[Headcount]", ("[Turnover rate]", "Turnover"), ("[Absence rate]", "Absence"), ("[Time in grade (years)]", "Time in grade")], "Country, site and team",
            matrix=[(country, "Country"), ("dim_employee.location", "Site"), ("dim_employee.org_unit", "Team")])

    p = Page("country", "Country detail", "Reached by drill through from the overview. Without a country it shows every country you may see.", drill=country)
    p.cards(80, kpis)
    p.bar(24, 164, 400, 264, family, "[Turnover rate]", "Turnover by job family")
    p.bar(434, 164, 400, 264, family, "[Absence rate]", "Absence rate by job family")
    p.bar(844, 164, 412, 264, f"{F}.exit_reason", "[Exits 12M]", "Why people left", filters=where(f"{F}.exit_reason", "-", True), sub="Exits, last 12 months")
    p.bar(24, 438, 400, 266, f"{F}.tenure_band", "[Voluntary turnover rate]", "Resignation rate by length of service", sort=(f"{F}.tenure_band", "Ascending"))
    p.bar(434, 438, 400, 266, f"{F}.tig_band", "[Voluntary turnover rate]", "Resignation rate by time in grade", sort=(f"{F}.tig_band", "Ascending"), sub="Only staff with 5+ years of service",
          filters=where(f"{F}.tenure_band", ["5-10 years", "over 10 years"]))
    p.table(844, 438, 412, 266, ["[Headcount]", ("[Turnover rate]", "Turnover"), ("[Absence rate]", "Absence")], "Sites and teams", matrix=[("dim_employee.location", "Site"), ("dim_employee.org_unit", "Team")])

    p = Page("governance", "KPI governance", "One definition per KPI. The same data gives different answers when each country uses its own rule.", ignore=[(4, 3)])
    p.table(24, 80, 1232, 190, [("kpi_variants.kpi", "KPI"), ("kpi_variants.rule", "Group standard formula"), ("[KPI value text]", "Value")], "Group standard", total=False, font=10,
            filters=where("kpi_variants.definition", "Group standard"), widths={"kpi_variants.kpi": 220, "kpi_variants.rule": 760, "_Measures.KPI value text": 180})
    p.slicer(24, 280, 404, 58, "kpi_variants.kpi", "Choose a KPI", default="Turnover rate", single=True)
    p.slicer(438, 280, 404, 58, country, "Population (whole group if empty)")
    p.bar(24, 348, 500, 356, "kpi_variants.definition", "[Difference to standard]", "Difference to the group standard", sub="Same people, same period, six definitions")
    p.table(534, 348, 722, 356, [("kpi_variants.definition", "Definition"), ("kpi_variants.rule", "Rule (invented for this project)"), ("[KPI value text]", "Value"), ("[Difference to standard]", "Difference")], "What each definition does",
            total=False, font=10, widths={"kpi_variants.definition": 180, "kpi_variants.rule": 340, "_Measures.KPI value text": 85, "_Measures.Difference to standard": 85})

    p = Page("quality", "Data quality scorecard", "Values are repaired only when another field proves the right answer. The rest goes to local HR.")
    p.cards(80, [("[Issues found]", "Issues found"), ("[Issues fixed]", "Fixed by rule"), ("[Issues open]", "Open for local HR"), ("[Error-free employees before]", "Employees without errors, before"), ("[Error-free employees after]", "Employees without errors, after")])
    p.table(24, 164, 790, 540, [("dq_scorecard.dimension", "Dimension"), ("dq_scorecard.rule", "Check"), ("dq_scorecard.treatment", "Treatment"), ("[Issues found]", "Found"), ("[Issues fixed]", "Fixed"), ("[Issues open]", "Open")], "Rules and results",
            sort=("[Issues found]", "Descending"), widths={"dq_scorecard.dimension": 90, "dq_scorecard.rule": 235, "dq_scorecard.treatment": 250, "_Measures.Issues found": 56, "_Measures.Issues fixed": 56, "_Measures.Issues open": 56})
    p.bar(824, 164, 432, 220, country, "[Issues found]", "Issues by country")
    p.table(824, 394, 432, 310, [("dq_issue_log.employee_id", "Employee ID"), ("dq_issue_log.field", "Field"), ("dq_issue_log.old_value", "Value in extract")], "Worklist for local HR", filters=where("dq_issue_log.status", "Open"), total=False, sub="Open issues only")

    p = Page("planning", "Workforce planning", "Three-year forecast by job family. Move the sliders to test hiring and attrition.")
    p.slicer(24, 80, 400, 84, "Hiring level.Hiring level", "Hiring, % of the last 12 months", mode="Single", default=100)
    p.slicer(434, 80, 400, 84, "Attrition change.Attrition change", "Change in yearly attrition, percentage points", mode="Single", default=0)
    p.slicer(844, 80, 412, 84, country, "Country")
    p.cards(174, [("[Headcount today]", "Headcount today"), ("[Available headcount]", "Available in Nov 2029"), ("[Needed headcount]", "Needed in Nov 2029"), ("[Headcount gap]", "Gap in Nov 2029"), ("[Extra hires per year]", "Extra hires a year to close it")])
    p.line(24, 258, 390, 446, "forecast_year.Year", [("[Needed headcount]", "Needed"), ("[Available headcount]", "Available"), ("[Staff remaining]", "Available without hiring")], "Needed and available headcount")
    p.bar(424, 258, 320, 446, family, "[Headcount gap]", "Gap by job family, Nov 2029", sub="Plus = people missing")
    p.table(754, 258, 502, 446, [(family, "Job family"), ("[Headcount today]", "Today"), ("[Retirements by 2029]", "Retire by 2029"), ("[Planned attrition rate]", "Attrition"), ("[Needed headcount]", "Needed"), ("[Available headcount]", "Available"), ("[Headcount gap]", "Gap")], "Detail by job family", font=8.5)

    p = Page("insight", "Findings for HR leadership", "What the numbers mean and what to do next.")
    p.add("card", 24, 78, 1232, 34, {"Values": ["[Insight access]"]}, dict(labels=props(fontSize=lit(10.5), color=color(INK)), categoryLabels=props(show=lit(False))), plain=True)
    p.table(24, 118, 1232, 500, [("insights.insight_no", "No."), ("insights.headline", "Finding"), ("insights.evidence", "Evidence"), ("insights.recommendation", "Recommendation")], None, total=False, font=13, sort=("insights.insight_no", "Ascending"),
            widths={"insights.insight_no": 45, "insights.headline": 300, "insights.evidence": 430, "insights.recommendation": 430})
    p.text(24, 628, 1232, 76, [[("How sure are we? ", 10.5, True, INK), ("Findings 1 and 4 show a link, not a cause; exit interviews should confirm the reason. Finding 3 depends on the planned demand growth. The patterns were built into synthetic data, so they show the method, not facts about a real company.", 10.5, False, MUTED)]], plain=False)


if __name__ == "__main__":
    build_model.build()
    shell()
    pages()
    print("wrote", sum(1 for x in HERE.rglob("*") if x.is_file()), "files")
