"""Charts must show exactly the engine's numbers and must change when an input changes."""
import copy, os
import numpy as np
import pytest
from tea import analysis, charts
from tea.engine import run
from tea.model import load_case

CASES = os.path.join(os.path.dirname(__file__), "..", "cases")
NAMES = ["case1_ic_line_textbook", "case2_formic_acid_paper", "case2_formic_acid_oman_duqm", "case3_custom_hdpe_pipe_sohar"]


def load(n):
    return load_case(os.path.join(CASES, n + ".json"))


def tr(fig, name):
    return next(t for t in fig.data if t.name == name)


def net_bars(fig):
    """Annual net cash flow, rebuilt from the positive and negative bar traces."""
    ys = [np.array(t.y, dtype=float) for t in fig.data if str(t.name).startswith("Annual net cash flow")]
    return np.nansum(np.vstack(ys), axis=0)


@pytest.mark.parametrize("name", NAMES)
def test_charts_match_engine(name):
    p = load(name); r = run(p); cf = r.cf; k = r.kpi; cur = k["currency"]
    f = charts.cashflow_chart(r, cur)
    assert np.allclose(net_bars(f) * 1e6, cf["Project net cash flow"])
    assert np.allclose(np.array(tr(f, "Cumulative, discounted (dashed)").y)[-1] * 1e6, k["NPV (project, after tax)"])
    # stacked timeline components add up to the net cash flow in every year
    tl = charts.timeline_chart(r, cur)
    assert np.allclose(sum(np.array(t.y, dtype=float) for t in tl.data) * 1e6, cf["Project net cash flow"], atol=1e-3)
    # CAPEX chart total = FCI; OPEX chart total = cash OPEX in the steady-state year
    cx = charts.capex_breakdown(r, cur)
    assert np.isclose(sum(np.nansum(np.array(t.x, dtype=float)) for t in cx.data) * 1e6, k["FCI (base-year money)"])
    ox = charts.opex_breakdown(r, cur)
    sk = k["Steady-state operating year"] + r.trace["C"] - 1
    assert np.isclose(np.nansum(np.array(ox.data[0].x, dtype=float)) * 1e6, cf["Total cash OPEX"][sk])
    # break-even chart: revenue = cash cost at the break-even KPI
    be = charts.breakeven_chart(r, cur, "t")
    q = k["Break-even sales volume (cash)"]
    rev = (k["Selling price (main product)"] + k["By-product revenue per unit sold"]) * q
    cost = k["Annual fixed OPEX (steady state)"] + k["Variable cost per unit sold"] * q
    assert np.isclose(rev, cost)
    if "Cash break-even point" in [t.name for t in be.data]:
        assert np.isclose(tr(be, "Cash break-even point").y[0] * 1e6, rev)
    # tornado base line = engine NPV
    base, tdf = analysis.tornado(p, 0.8, 1.2, with_msp=False)
    assert np.isclose(base["NPV"], k["NPV (project, after tax)"])


def test_charts_update_when_input_changes():
    p = load("case3_custom_hdpe_pipe_sohar"); r1 = run(p)
    q = copy.deepcopy(p); q["products"][0]["price"] *= 1.05; r2 = run(q)
    a, b = charts.cashflow_chart(r1, "OMR"), charts.cashflow_chart(r2, "OMR")
    assert not np.allclose(net_bars(a), net_bars(b))
    assert f"{r2.kpi['NPV (project, after tax)']/1e6:,.2f}" in b.layout.title.text
    ta, tb = charts.timeline_chart(r1, "OMR"), charts.timeline_chart(r2, "OMR")
    assert not np.allclose(tr(ta, "Total revenue").y, tr(tb, "Total revenue").y)
    ba, bb = charts.breakeven_chart(r1, "OMR", "t"), charts.breakeven_chart(r2, "OMR", "t")
    assert not np.allclose(tr(ba, "Revenue").y, tr(bb, "Revenue").y)


def test_rate_table_rechecks_npv_and_irr_from_cash_flows():
    from tea import analysis
    for name in NAMES + ["case2_formic_acid_oman_duqm_incentives"]:
        rt = analysis.rate_table(load(name), with_msp=False)
        assert rt["Check passed"].all(), name
        assert {0.07, 0.08, 0.088, 0.10} <= set(round(r, 6) for r in rt["Hurdle rate"])


def test_case2_runs_labelled_and_paper_scenario_present():
    from tea import analysis
    p = load("case2_formic_acid_paper")
    assert p["discount"]["rate"] == 0.10 and "not an official oman rate" in p["discount"]["basis"].lower()
    rt = analysis.rate_table(p, with_msp=False)
    assert "Paper reproduction (7 %)" in set(rt["Run"]) and "Base case" in set(rt["Run"])
    gr, ga = analysis.group_comparison("case2")
    assert list(ga["Run"]) == ["Paper-basis case", "Duqm case", "Duqm with incentives"]
    d = load("case2_formic_acid_oman_duqm")["case_notes"]["conclusion"]
    assert d.startswith("At the assumed 10% hurdle rate, the Duqm case does not meet the NPV acceptance criterion.")


def test_chart_layout_rules():
    """Legends above the plot, units on axes, horizontal bars for long names,
    break-even label inside the plot area, thinned year ticks for long projects."""
    p = load("case2_formic_acid_oman_duqm")
    p["timing"]["operating_years"] = 25
    r = run(p); cur = r.kpi["currency"]
    cf = charts.cashflow_chart(r, cur)
    assert cf.layout.legend.y >= 1 and cf.layout.legend.yanchor == "bottom"
    assert "million" in cf.layout.yaxis.title.text
    assert len(cf.data[0].x) == 27                       # every year plotted
    assert len(cf.layout.xaxis.tickvals) <= 15            # but fewer year labels
    be = charts.breakeven_chart(r, cur, "t")
    ann = [a for a in be.layout.annotations if "break-even" in (a.text or "").lower()]
    assert ann and ann[0].xref == "paper" and 0 <= ann[0].x <= 1 and 0 <= ann[0].y <= 1
    base, tdf = analysis.tornado(p, 0.8, 1.2, with_msp=False)
    tor = charts.tornado_chart(base, tdf, cur, 0.8, 1.2)
    assert all(t.orientation == "h" for t in tor.data)
    scdf, _ = analysis.scenarios(p)
    assert charts.scenario_chart(scdf, cur).data[0].orientation == "h"
    sp = charts.spider_chart(analysis.spider(p, metric="NPV"), cur)
    assert sp.layout.legend.x > 1                          # legend beside the plot, not over it
