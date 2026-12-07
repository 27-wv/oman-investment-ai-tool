"""Regenerate sample_outputs/ (PDF assessment + Excel model per example case and
for the ammonia test project) with the same run function the app's
Run Assessment button uses."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pandas as pd
from tea import report
from tea.workflow import blank_project, load_example, run_assessment


def ammonia_test():
    """Test assumptions given by the user for checking the tool (not real data)."""
    p = blank_project()
    p["meta"].update(name="Ammonia test case (test assumptions)", product="Ammonia")
    p["technical"]["nameplate_capacity"] = 10000
    p["timing"]["operating_years"] = 3
    p["products"] = [{"label": "Ammonia", "is_main": True, "price": 300.0, "status": "user"}]
    p["capex"] = [{"label": "Plant", "value": 3_000_000.0, "status": "user"}]
    p["variable_costs"] = [{"label": "Electricity", "specific_consumption": 5000.0, "consumption_unit": "kWh",
                            "unit_price": 0.020, "status": "user"}]
    p["fixed_costs"] = [{"label": "Fixed costs", "value": 500_000.0, "status": "user"}]
    p["working_capital"]["value"] = 300_000.0
    return p


out = ROOT / "sample_outputs"; out.mkdir(exist_ok=True)
jobs = [(f.stem, load_example(f.name)) for f in sorted((ROOT / "cases").glob("case[12]_*.json"))]
jobs.append(("new_project_ammonia_test", ammonia_test()))
for stem, p in jobs:
    r = run_assessment(p, 1)
    extras = {"Scenario results": r["scenarios"], "Location comparison": r["locations"][0].drop(columns=["id"]),
              "Rule-based input checks": pd.DataFrame(r["checks"])}
    (out / f"{stem}_assessment.pdf").write_bytes(report.build_pdf(r["inputs"], r["res"], r["figs"], extras, run_info=r))
    (out / f"{stem}_model.xlsx").write_bytes(report.build_xlsx(r["inputs"], r["res"], {"Scenario results": r["scenarios"]}, run_info=r))
    k = r["res"].kpi
    print(stem, "NPV", round(k["NPV (project, after tax)"], 2), "IRR", k["IRR (project, after tax)"])
