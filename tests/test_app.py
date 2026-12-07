"""Headless UI workflow tests with streamlit.testing.AppTest (the real-browser
checks are in tools/browser_checks.py)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from streamlit.testing.v1 import AppTest

from tea.workflow import canon

APP = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")


def metric_vals(at):
    return {m.label: m.value for m in at.metric}


def start(group):
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception, at.exception
    at.button(key=f"open_{group}").click().run()
    assert not at.exception, at.exception
    return at


def record(at):
    return at.session_state["projects"][at.session_state["cur"]]


def number(at, label_start):
    return [n for n in at.number_input if n.label.startswith(label_start)][0]


def test_home_has_three_cards():
    at = AppTest.from_file(APP, default_timeout=120).run()
    labels = [b.label for b in at.button]
    for lab in ("Open Case 1", "Open Case 2", "Start new project"):
        assert lab in labels
    md = " ".join(m.value for m in at.markdown)
    for t in ("Integrated Circuit Production Line", "Formic Acid Plant", "New Project in Oman",
              "Explore two case studies or assess your own manufacturing project in Oman.",
              "For preliminary investment screening."):
        assert t in md


def test_no_calculation_until_run_and_edits_kept():
    at = start("case2")
    assert record(at)["run"] is None and not at.metric
    number(at, "Operating life").set_value(12).run()
    number(at, "Discount rate").set_value(8.0).run()
    assert record(at)["run"] is None, "a calculation ran before Run Assessment"
    at.button(key="run_btn").click().run()
    r = record(at)["run"]
    assert r is not None and r["inputs"]["timing"]["operating_years"] == 12
    assert abs(r["inputs"]["discount"]["rate"] - 0.08) < 1e-12
    assert "NPV (USD million)" in metric_vals(at)


def test_results_change_only_after_run():
    at = start("case1")
    at.button(key="run_btn").click().run()
    npv1 = record(at)["run"]["res"].kpi["NPV (project, after tax)"]
    at.segmented_control(key="step|case1:0").set_value("1 · Project inputs").run()
    number(at, "Discount rate").set_value(9.0).run()
    assert record(at)["run"]["res"].kpi["NPV (project, after tax)"] == npv1
    assert any("Inputs changed. Click Run Assessment to update results." in w.value for w in at.warning)
    at.button(key="run_btn").click().run()
    assert record(at)["run"]["id"] == 2
    assert record(at)["run"]["res"].kpi["NPV (project, after tax)"] != npv1


def test_new_project_is_clean_and_validation_names_fields():
    at = start("case2")
    at.button(key="run_btn").click().run()
    at.session_state["view"] = "home"
    at.run()
    at.button(key="open_new").click().run()
    d = record(at)["draft"]
    assert d["products"] == [] and d["capex"] == [] and d["variable_costs"] == [] and d["fixed_costs"] == []
    assert d["technical"]["nameplate_capacity"] is None and d["working_capital"]["value"] is None
    assert d["options"] == {"include_tax": False, "include_financing": False}
    at.button(key="run_btn").click().run()
    errs = record(at)["errors"]
    fields = {(e["Section"], e["Field"]) for e in errs}
    assert ("Production & timing", "Nameplate capacity") in fields
    assert ("Revenue", "Products table") in fields and ("Capital & land", "CAPEX table") in fields
    assert record(at)["run"] is None


def test_ammonia_case_through_app_state():
    at = start("new")
    d = record(at)["draft"]
    number(at, "Nameplate capacity").set_value(10000.0).run()
    number(at, "Operating life").set_value(3).run()
    number(at, "Working capital").set_value(300000.0).run()
    d = record(at)["draft"]
    # tables are edited in the browser test; here the rows are placed in the draft directly
    d["products"] = [{"label": "Ammonia", "is_main": True, "price": 300.0}]
    d["capex"] = [{"label": "Plant", "value": 3e6}]
    d["variable_costs"] = [{"label": "Electricity", "specific_consumption": 5000.0, "unit_price": 0.02}]
    d["fixed_costs"] = [{"label": "Fixed costs", "value": 5e5}]
    record(at)["V"] += 1
    at.run()
    at.button(key="run_btn").click().run()
    assert not at.exception, at.exception
    k = record(at)["run"]["res"].kpi
    assert [round(x) for x in record(at)["run"]["res"].cf["Project net cash flow"]] == [-3300000, 1500000, 1500000, 1800000]
    assert abs(k["NPV (project, after tax)"] - 655672.43) < 0.01
    assert abs(k["IRR (project, after tax)"] - 0.2062) < 0.0001


def test_load_each_variant_and_run():
    for g, n in (("case1", 2), ("case2", 3)):
        at = start(g)
        from tea.workflow import CASE_GROUPS
        for i in range(n):
            if i:
                at.segmented_control(key=f"variant|{g}").set_value(CASE_GROUPS[g]["variants"][i][0]).run()
            assert at.session_state["cur"] == f"{g}:{i}"
            r = record(at)
            assert r["saved_sig"] == canon(r["draft"]), "opening a case must not change its inputs"
            at.button(key="run_btn").click().run()
            assert not at.exception, (g, i, at.exception)
            assert record(at)["run"] is not None, (g, i, record(at)["errors"])


def test_apply_location_needs_click_and_respects_tax_switch():
    at = start("new")
    at.selectbox(key="new|0|loc_pick").set_value("duqm_sez").run()
    assert record(at)["draft"]["meta"]["location"] == "custom"
    [b for b in at.button if b.label == "Apply location data"][0].click().run()
    d = record(at)["draft"]
    assert d["meta"]["location"] == "duqm_sez"
    assert any("taxes and customs are switched off" in str(x) for x in record(at)["loc_log"])
    assert d["tax"]["holiday_years"] == 0


def test_downloads_name_the_run():
    at = start("case1")
    at.button(key="run_btn").click().run()
    [b for b in at.button if b.label == "Build Excel workbook"][0].click().run()
    rid, data = record(at)["xlsx"]
    assert rid == 1 and data[:2] == b"PK"
    assert any(b.label == "Download Excel (Run 1)" for b in at.get("download_button"))


def test_ai_tab_without_credentials_does_not_break():
    os.environ.pop("ANTHROPIC_API_KEY", None)
    at = start("case1")
    at.button(key="run_btn").click().run()
    assert not at.exception
    assert any("No Anthropic credentials" in w.value for w in at.warning)
