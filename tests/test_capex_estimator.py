"""CAPEX estimator: hand calculation, range warnings, currency and handover.

The anchor case is Turton's centrifugal pump correlation, checked by hand:

    log10(Cp0) = K1 + K2 log10(S) + K3 (log10 S)^2
    K1 = 3.3892, K2 = 0.0536, K3 = 0.1538   (Turton et al. 2018, Table A.1)

    S = 10 kW -> log10(Cp0) = 3.3892 + 0.0536 + 0.1538 = 3.5966
                 Cp0        = 10^3.5966 = 3,950 USD   (2001 basis)
    CEPCI       2001 = 394.3, 2024 = 800.0
                 Cp(2024)   = 3,950 x 800/394.3 = 8,014 USD
    Fluids installation factor 1 + 0.3+0.8+0.3+0.2+0.3+0.2+0.1 = 3.2
                 installed   = 8,014 x 3.2 = 25,646 USD
"""
import math

import pytest

from tea import capex_estimator as ce
from tea.model import CASES, OMR_TO_USD, load_case

PUMP_CP0_2001 = 10 ** (3.3892 + 0.0536 * math.log10(10) + 0.1538 * math.log10(10) ** 2)


def test_hand_calculation_pump_purchased_and_installed():
    df, _ = ce.estimate([{"label": "P-101", "category": "Pumps", "type": "Centrifugal",
                          "material": "Carbon steel", "size": 10}],
                        target_year=2024, process_type="Fluids", currency="USD")
    r = df.iloc[0]
    assert r["Problem"] == ""
    cepci = ce.cepci_table()["cepci"]
    expected = PUMP_CP0_2001 * cepci.loc[2024] / cepci.loc[2001]
    assert r["Purchased cost"] == pytest.approx(expected, rel=1e-3)
    assert r["Purchased cost"] == pytest.approx(8014, rel=2e-3)
    assert r["Installed cost"] == pytest.approx(r["Purchased cost"] * 3.2, rel=1e-6)
    assert r["Cost year"] == 2001
    assert "Turton" in str(r["Correlation source"])


def test_installation_multiplier_matches_published_factors():
    assert ce.installation_multiplier("Fluids") == pytest.approx(3.2, abs=1e-9)
    # every process type must raise the cost, never lower it
    for p in ce.PROCESS_TYPES:
        assert ce.installation_multiplier(p) > 1.0


def test_currency_conversion_uses_the_cbo_peg():
    usd, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal",
                           "material": "Carbon steel", "size": 10}],
                         target_year=2024, currency="USD")
    omr, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal",
                           "material": "Carbon steel", "size": 10}],
                         target_year=2024, currency="OMR")
    assert usd.iloc[0]["Purchased cost"] == pytest.approx(
        omr.iloc[0]["Purchased cost"] * OMR_TO_USD, rel=1e-9)
    assert omr.iloc[0]["Purchased cost"] < usd.iloc[0]["Purchased cost"]


def test_escalation_follows_cepci():
    a, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal",
                         "material": "Carbon steel", "size": 10}], target_year=2001, currency="USD")
    b, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal",
                         "material": "Carbon steel", "size": 10}], target_year=2024, currency="USD")
    cepci = ce.cepci_table()["cepci"]
    ratio = cepci.loc[2024] / cepci.loc[2001]
    assert b.iloc[0]["Purchased cost"] / a.iloc[0]["Purchased cost"] == pytest.approx(ratio, rel=1e-6)
    assert a.iloc[0]["Purchased cost"] == pytest.approx(PUMP_CP0_2001, rel=1e-3)


def test_material_factor_raises_the_installed_cost():
    """The package applies the material factor to the installed cost, not the
    purchased cost (Hand/Sinnott convention). See the module docstring."""
    def row(mat):
        df, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal",
                              "material": mat, "size": 10}], target_year=2024, currency="USD")
        return df.iloc[0]
    cs, ss, exotic = row("Carbon steel"), row("Stainless steel"), row("Exotic material (welded)")
    assert ss["Installed cost"] > cs["Installed cost"]
    assert exotic["Installed cost"] > ss["Installed cost"]
    # purchased cost is the carbon-steel figure whatever the material
    assert ss["Purchased cost"] == pytest.approx(cs["Purchased cost"], rel=1e-9)


def test_number_of_units_scales_the_cost():
    def cost(n):
        df, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal",
                              "material": "Carbon steel", "size": 10, "num_units": n}],
                            target_year=2024, currency="USD")
        return df.iloc[0]["Purchased cost"]
    assert cost(3) > cost(1)


def test_size_above_published_range_is_warned():
    _, notes = ce.estimate([{"label": "Big pump", "category": "Pumps", "type": "Centrifugal",
                             "material": "Carbon steel", "size": 5000}],
                           target_year=2024, currency="USD")
    assert any("above the published range" in n for n in notes)
    assert any("Big pump" in n for n in notes)


def test_size_below_published_range_is_warned_and_refused():
    """The correlation will not extrapolate downwards, so the row must explain
    itself rather than returning a silent zero."""
    df, notes = ce.estimate([{"label": "Tiny pump", "category": "Pumps", "type": "Centrifugal",
                              "material": "Carbon steel", "size": 0.01}],
                            target_year=2024, currency="USD")
    assert any("below the published range" in n for n in notes)
    problem = df.iloc[0]["Problem"]
    assert "below the smallest size" in problem
    assert "1 shaft power, kW" in problem
    assert df.iloc[0]["Purchased cost"] == 0.0
    assert ce.totals(df)["failed"] == 1


def test_size_inside_the_range_gives_no_warning():
    _, notes = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal",
                             "material": "Carbon steel", "size": 10}],
                           target_year=2024, currency="USD")
    assert notes == []


def test_bad_rows_are_reported_per_row_not_raised():
    df, _ = ce.estimate([
        {"label": "ok", "category": "Pumps", "type": "Centrifugal", "material": "Carbon steel", "size": 10},
        {"label": "unknown", "category": "Not a category", "type": "x", "size": 1},
        {"label": "no size", "category": "Pumps", "type": "Centrifugal", "size": None},
        {"label": "zero", "category": "Pumps", "type": "Centrifugal", "size": 0},
    ], target_year=2024, currency="USD")
    assert len(df) == 4
    assert df.iloc[0]["Problem"] == ""
    assert "Unknown equipment" in df.iloc[1]["Problem"]
    assert "size greater than zero" in df.iloc[2]["Problem"]
    assert "size greater than zero" in df.iloc[3]["Problem"]
    t = ce.totals(df)
    assert t["items"] == 1 and t["failed"] == 3
    assert t["purchased"] == pytest.approx(df.iloc[0]["Purchased cost"])


def test_unknown_process_type_and_year_raise():
    item = [{"label": "P", "category": "Pumps", "type": "Centrifugal", "size": 10}]
    with pytest.raises(ValueError):
        ce.estimate(item, process_type="Plasma")
    with pytest.raises(ValueError):
        ce.estimate(item, target_year=1800)


def test_catalogue_has_turton_correlations_with_ranges():
    cat = ce.catalogue()
    assert len(cat) > 100
    t = cat[cat["Turton"]]
    assert len(t) > 50
    assert t["size min"].notna().all()
    assert t["size max"].notna().all()
    assert (t["size max"] > t["size min"]).all()
    assert "Pumps" in ce.categories(turton_only=True)


def test_project_capex_total_matches_the_engine_fci():
    """The comparison baseline must resolve % bases exactly as engine.run() does."""
    from tea.engine import run
    from tea.workflow import prepare
    for name in ("case1_ic_line_textbook.json", "case2_formic_acid_oman_duqm.json",
                 "case3_custom_hdpe_pipe_sohar.json"):
        p, _ = prepare(load_case(CASES / name))
        # engine FCI includes customs and non-recoverable VAT; compare the base only
        expected = float(run(p, compute_msp=False).trace["capex"]["Base amount"].sum())
        assert ce.project_capex_total(p) == pytest.approx(expected, rel=1e-9), name


def test_comparison_refuses_a_currency_mismatch():
    p = load_case(CASES / "case2_formic_acid_oman_duqm.json")       # USD project
    df, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal", "size": 10}],
                        target_year=2024, currency="OMR")
    with pytest.raises(ValueError):
        ce.comparison(p, df)


def test_comparison_reports_the_difference():
    p = load_case(CASES / "case2_formic_acid_oman_duqm.json")       # USD project
    df, _ = ce.estimate([{"label": "P", "category": "Pumps", "type": "Centrifugal", "size": 10}],
                        target_year=2024, currency="USD")
    comp = ce.comparison(p, df)
    assert "difference" in comp.iloc[-1]["Basis"]
    assert comp.iloc[-1]["Amount"] < 0            # one small pump is far below the real plant


def test_handover_rows_are_labelled_derived_with_a_source():
    df, _ = ce.estimate([
        {"label": "P-101", "category": "Pumps", "type": "Centrifugal", "material": "Carbon steel", "size": 10},
        {"label": "P-102", "category": "Pumps", "type": "Centrifugal", "material": "Carbon steel", "size": 20},
    ], target_year=2024, currency="OMR")
    one = ce.to_capex_rows(df, one_row=True)
    assert len(one) == 1
    assert one[0]["status"] == "derived"
    assert one[0]["source"] == ce.SOURCE_CORRELATIONS
    assert one[0]["basis"] == "abs" and one[0]["group"] == "Equipment"
    assert one[0]["value"] == pytest.approx(df["Installed cost"].sum(), abs=0.01)
    many = ce.to_capex_rows(df, one_row=False)
    assert len(many) == 2
    assert all(r["status"] == "derived" for r in many)
    assert sum(r["value"] for r in many) == pytest.approx(one[0]["value"], abs=0.02)
    assert ce.to_capex_rows(df.iloc[0:0]) == []


def test_handover_rows_are_accepted_by_the_engine():
    """Rows copied into the CAPEX table must run without further editing."""
    from tea.engine import run
    from tea.workflow import prepare
    p = load_case(CASES / "case3_custom_hdpe_pipe_sohar.json")
    before = run(*prepare(p)[:1], compute_msp=False).kpi["FCI (base-year money)"]
    df, _ = ce.estimate([{"label": "P-101", "category": "Pumps", "type": "Centrifugal",
                          "material": "Carbon steel", "size": 10}],
                        target_year=2024, currency=p["meta"]["currency"])
    p["capex"].extend(ce.to_capex_rows(df))
    after = run(*prepare(p)[:1], compute_msp=False).kpi["FCI (base-year money)"]
    assert after > before


def test_sources_used_are_registered():
    from tea.model import load_sources
    src = load_sources()
    for sid in (ce.SOURCE_CORRELATIONS, ce.SOURCE_PACKAGE, ce.SOURCE_CEPCI):
        assert sid in src, sid
        assert src[sid].get("name") and src[sid].get("accessed")


def test_estimator_items_do_not_make_results_stale():
    """The estimator is a scratch pad: editing it must not invalidate a run."""
    from tea.workflow import canon
    p = load_case(CASES / "case2_formic_acid_oman_duqm.json")
    a = canon(p)
    p["capex_estimate"] = {"items": [{"label": "P-101", "equipment": "Pumps — Centrifugal"}]}
    assert canon(p) == a
