"""Engine tests against published textbook solutions and integrity rules.
Published values: Sullivan, Wicks & Koelling (2019), Engineering Economy 17th ed."""
import copy, json, os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from tea.engine import run, InputError
from tea.model import load_case

CASES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cases")


def simple(capital, annual, years, t, marr, macrs=None, mv=0.0, opex=0.0):
    cls = {"m": {"method": "macrs", "macrs_class": macrs}} if macrs else {"m": {"method": "none"}}
    return {"meta": {"currency": "USD", "product_unit": "USD"},
            "technical": {"nameplate_capacity": annual, "utilization": 1, "yield": 1},
            "timing": {"construction_years": 1, "operating_years": years},
            "products": [{"label": "Revenue/savings", "is_main": True, "price": 1.0}],
            "capex": [{"label": "Asset", "group": "Equipment", "value": capital, "dep_class": "m", "vatable": False}],
            "depreciation": {"classes": cls}, "end_of_life": {"salvage_share": {"m": mv / capital}},
            "fixed_costs": [{"label": "Expenses", "value": opex}] if opex else [],
            "tax": {"cit_rate": t, "loss_mode": "immediate"}, "financing": {}, "discount": {"rate": marr}}


def test_example_7_18_ic_line():
    r = run(load_case(os.path.join(CASES, "case1_ic_line_textbook.json")))
    assert r.kpi["NPV (project, after tax)"] == pytest.approx(6_158_093, abs=1)
    assert round(r.kpi["IRR (project, after tax)"], 3) == 0.153
    atcf = [-70275000, 19500000, 21300000, 19380000, 18228000, 17364000 + 12003000]
    assert list(r.cf["Project net cash flow"].round(0)) == atcf


def test_example_7_15_macrs5_with_recapture():
    r = run(simple(180_000, 36_000, 10, 0.38, 0.10, macrs=5, mv=30_000))
    assert r.kpi["NPV (project, after tax)"] == pytest.approx(17_208, abs=5)
    assert round(r.kpi["IRR (project, after tax)"], 3) == 0.124
    assert round(r.kpi["Before-tax project IRR"], 3) == 0.161


def test_example_7_16_macrs10():
    r = run(simple(180_000, 36_000, 10, 0.38, 0.10, macrs=10, mv=30_000))
    assert r.kpi["NPV (project, after tax)"] == pytest.approx(9_136, abs=10)
    assert round(r.kpi["IRR (project, after tax)"], 3) == 0.112


def test_example_7_17a_disposal_before_recovery_period():
    r = run(simple(50_000, 20_000, 4, 0.40, 0.07, macrs=7, opex=3_000))
    assert r.kpi["NPV (project, after tax)"] == pytest.approx(1_026, abs=3)


def test_case_6_7_ned_and_larry_before_tax_irr():
    savings = 0.031 * 10_625_000 + 0.008 * 10_625_000 + 1300 * 0.5 * 20
    r = run(simple(1_200_000, savings, 6, 0.0, 0.15))
    assert round(r.kpi["IRR (project, after tax)"], 3) == 0.272


def test_missing_value_raises_clear_error():
    p = load_case(os.path.join(CASES, "case3_custom_hdpe_pipe_sohar.json"))
    p["technical"]["nameplate_capacity"] = None
    with pytest.raises(InputError, match="Missing value: Nameplate capacity"):
        run(p)


def test_invalid_range_raises():
    p = load_case(os.path.join(CASES, "case3_custom_hdpe_pipe_sohar.json"))
    p["technical"]["utilization"] = 1.3
    with pytest.raises(InputError, match="above the allowed maximum"):
        run(p)


def test_holiday_needs_documented_eligibility():
    p = load_case(os.path.join(CASES, "case3_custom_hdpe_pipe_sohar.json"))
    p["tax"]["holiday_years"] = 5
    p["tax"]["holiday_eligibility_documented"] = False
    a = run(p)
    p["tax"]["holiday_eligibility_documented"] = True
    b = run(p)
    assert any("NOT applied" in w for w in a.warnings)
    assert b.kpi["NPV (project, after tax)"] >= a.kpi["NPV (project, after tax)"]


def test_financing_not_in_project_cash_flow():
    p = load_case(os.path.join(CASES, "case3_custom_hdpe_pipe_sohar.json"))
    a = run(p)
    q = copy.deepcopy(p); q["financing"]["debt_share"] = 0.0
    b = run(q)
    assert a.kpi["NPV (project, after tax)"] == pytest.approx(b.kpi["NPV (project, after tax)"])
    assert a.kpi["Equity NPV"] is not None and b.kpi["Equity NPV"] is None


def test_recoverable_vat_has_no_cost_and_nonrecoverable_is_capitalised_once():
    p = load_case(os.path.join(CASES, "case3_custom_hdpe_pipe_sohar.json"))
    base = run(p)
    q = copy.deepcopy(p); q["tax"]["vat_rate"] = 0.0
    assert run(q).kpi["NPV (project, after tax)"] == pytest.approx(base.kpi["NPV (project, after tax)"])
    q = copy.deepcopy(p); q["tax"]["vat_nonrecoverable_share"] = 1.0
    r = run(q)
    vat_capex = r.trace["capex"]["Non-recoverable VAT"].sum()
    assert vat_capex > 0
    assert r.kpi["FCI (base-year money)"] == pytest.approx(base.kpi["FCI (base-year money)"] + vat_capex)


def test_working_capital_recovered_once():
    p = load_case(os.path.join(CASES, "case3_custom_hdpe_pipe_sohar.json"))
    r = run(p)
    assert r.cf["Working capital"].sum() == pytest.approx(r.cf["Working capital recovery"].sum())


def test_loss_carryforward_expiry():
    p = simple(100.0, 10.0, 8, 0.15, 0.1, macrs=None, opex=0)
    p["tax"]["loss_mode"] = "carryforward"; p["tax"]["loss_carryforward_years"] = 1
    p["startup"] = {"amount": 30.0}   # loss of 30 at k=0, may only be used in k=1
    r = run(p)
    # year 1 taxable 10, uses 10 of the loss; remaining 20 expires
    assert r.cf["Income tax (project)"][1] == pytest.approx(0.0)
    assert r.cf["Income tax (project)"][2] == pytest.approx(1.5)


def test_msp_gives_zero_npv():
    p = load_case(os.path.join(CASES, "case2_formic_acid_oman_duqm.json"))
    r = run(p)
    q = copy.deepcopy(p); q["products"][0]["price"] = r.kpi["Minimum selling price (NPV = 0)"]
    assert abs(run(q, compute_msp=False).kpi["NPV (project, after tax)"]) < 1.0


def test_ammonia_switches_off_gives_reference_results():
    """User test case: both switches off, 10 % and 12 % discount rates."""
    from tea.workflow import blank_project, prepare
    p = blank_project()
    p["technical"]["nameplate_capacity"] = 10000
    p["timing"]["operating_years"] = 3
    p["products"] = [{"label": "Ammonia", "is_main": True, "price": 300.0}]
    p["capex"] = [{"label": "Plant", "value": 3e6}]
    p["variable_costs"] = [{"label": "Electricity", "specific_consumption": 5000.0, "unit_price": 0.02}]
    p["fixed_costs"] = [{"label": "Fixed", "value": 5e5}]
    p["working_capital"]["value"] = 3e5
    p["tax"]["cit_rate"] = 0.15          # a draft value: must have no effect while the switch is off
    r = run(prepare(p)[0])
    assert [round(x, 2) for x in r.cf["Project net cash flow"]] == [-3300000, 1500000, 1500000, 1800000]
    assert round(r.kpi["NPV (project, after tax)"], 2) == 655672.43
    assert round(r.kpi["IRR (project, after tax)"] * 100, 2) == 20.62
    p["discount"]["rate"] = 0.12
    r = run(prepare(p)[0])
    assert round(r.kpi["NPV (project, after tax)"], 2) == 516280.98
    assert round(r.kpi["IRR (project, after tax)"] * 100, 2) == 20.62


def test_financing_switch_off_ignores_loan_draft():
    from tea.workflow import load_example
    p = load_example("case3_custom_hdpe_pipe_sohar.json")
    on = run(p)
    p["options"]["include_financing"] = False
    off = run(p)
    assert on.kpi["NPV (project, after tax)"] == off.kpi["NPV (project, after tax)"]
    assert off.kpi["Equity IRR"] is None and on.kpi["Equity IRR"] is not None
