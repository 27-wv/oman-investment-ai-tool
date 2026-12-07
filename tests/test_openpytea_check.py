"""The OpenPyTEA cross-check must keep holding.

validation/openpytea_check.py writes a report; these tests assert the findings
it reports, so a change to the engine that broke the agreement would fail here
rather than only showing up the next time someone reran the script by hand.
"""
import pytest

openpytea = pytest.importorskip("openpytea")

from validation import openpytea_check as chk        # noqa: E402
from tea.engine import npv as tea_npv                # noqa: E402
from tea.engine import run                           # noqa: E402


@pytest.fixture(scope="module")
def both():
    res = run(chk.tea_project(), compute_msp=False)
    plant = chk.openpytea_plant()
    return res, plant, plant.to_dict()


def test_tool_reproduces_the_hand_calculation(both):
    """The reference the README documents, independent of OpenPyTEA."""
    res, _, _ = both
    cf = [round(float(x), 2) for x in res.cf["Project net cash flow"]]
    assert cf == [-3_300_000.0, 1_500_000.0, 1_500_000.0, 1_800_000.0]
    assert res.kpi["NPV (project, after tax)"] == pytest.approx(655_672.43, abs=0.01)
    assert res.kpi["IRR (project, after tax)"] == pytest.approx(0.2062, abs=1e-4)


def test_capital_revenue_and_opex_agree(both):
    res, plant, d = both
    k = res.kpi
    assert k["FCI (base-year money)"] == pytest.approx(float(plant.fixed_capital), rel=1e-9)
    assert k["Working capital"] == pytest.approx(float(plant.working_capital), rel=1e-9)
    assert k["Annual revenue (steady state, base-year money)"] == pytest.approx(
        float(plant.revenue), rel=1e-9)
    assert k["Annual variable OPEX (steady state)"] == pytest.approx(
        float(d["variable_opex"]["total"]), rel=1e-9)
    assert k["Annual fixed OPEX (steady state)"] == pytest.approx(
        float(d["fixed_opex"]["total"]), rel=1e-9)


def test_annual_cash_flows_agree_to_the_cent(both):
    res, _, d = both
    ours = [float(x) for x in res.cf["Project net cash flow"]]
    theirs = [float(x) for x in d["cash_flow"]["cash_flow"][0]]
    assert len(ours) == len(theirs)
    for a, b in zip(ours, theirs):
        assert a == pytest.approx(b, abs=0.01)


def test_irr_agrees(both):
    res, _, d = both
    assert res.kpi["IRR (project, after tax)"] == pytest.approx(float(d["metrics"]["irr"]), abs=1e-6)


def test_npv_differs_only_by_the_first_year_discounting_convention(both):
    """The documented difference: OpenPyTEA discounts year 0, this tool does not.

    If this ever stops holding exactly, the reconciliation in
    validation/openpytea_check.md is out of date and must be rewritten.
    """
    res, _, d = both
    ours = res.kpi["NPV (project, after tax)"]
    theirs = float(d["metrics"]["npv"])
    assert ours != pytest.approx(theirs, rel=1e-6)          # they really do differ
    assert ours / theirs == pytest.approx(1 + chk.RATE, rel=1e-6)
    shifted = tea_npv(chk.RATE, [float(x) for x in res.cf["Project net cash flow"]]) / (1 + chk.RATE)
    assert shifted == pytest.approx(theirs, abs=0.01)       # nothing unexplained left
