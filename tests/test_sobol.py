"""Global (Sobol) sensitivity: shape, reproducibility and sane index values.

Small sample sizes are used so the suite stays fast; the numbers are checked
for structure and bounds, not for converged values.
"""
import copy

import pytest

from tea import analysis, charts
from tea.model import CASES, load_case
from tea.workflow import prepare


@pytest.fixture(scope="module")
def project():
    p, _ = prepare(load_case(CASES / "case2_formic_acid_oman_duqm.json"))
    return p


@pytest.fixture(scope="module")
def result(project):
    return analysis.sobol_sensitivity(project, n=16)


def test_params_exclude_discrete_operating_life(project):
    names = analysis.sobol_params(project)
    assert len(names) >= 2
    assert "Operating life" not in names          # rounded to whole years, see METHODS.md
    assert set(names) <= set(analysis.SENS_PARAMS)
    # the same parameters the tornado chart uses, minus the excluded ones
    assert set(names) <= set(analysis.applicable_params(project))


def test_shape_and_columns(result, project):
    assert result["reason"] == ""
    df = result["indices"]
    assert df is not None
    assert list(df.columns) == ["Parameter", "S1", "S1 conf", "ST", "ST conf", "Interaction (ST - S1)"]
    assert len(df) == len(analysis.sobol_params(project))
    assert df["ST"].is_monotonic_increasing          # sorted for the horizontal bar chart


def test_run_count_matches_saltelli_formula(result, project):
    d = len(analysis.sobol_params(project))
    assert result["meta"]["runs"] == 16 * (d + 2)    # calc_second_order False
    assert result["meta"]["failed"] == 0


def test_indices_are_in_a_sane_range(result):
    df = result["indices"]
    # bootstrap noise at n = 16 allows a little overshoot; nothing should be wild
    assert df["ST"].between(-0.2, 1.5).all()
    assert df["S1"].between(-0.5, 1.5).all()
    assert (df["Interaction (ST - S1)"] >= 0).all()
    assert df[["S1 conf", "ST conf"]].ge(0).all().all()


def test_main_product_price_dominates(project):
    """A price-driven project: the selling price must carry most of the variance."""
    out = analysis.sobol_sensitivity(project, n=64)
    df = out["indices"]
    top = df.sort_values("ST", ascending=False).iloc[0]
    assert top["Parameter"] == "Main product price"
    assert top["ST"] > 0.3


def test_reproducible_with_the_same_seed(project):
    a = analysis.sobol_sensitivity(project, n=16, seed=7)["indices"]
    b = analysis.sobol_sensitivity(project, n=16, seed=7)["indices"]
    assert a.equals(b)


def test_different_seed_changes_the_sample(project):
    a = analysis.sobol_sensitivity(project, n=16, seed=7)["indices"]
    c = analysis.sobol_sensitivity(project, n=16, seed=8)["indices"]
    assert not a["ST"].equals(c["ST"])


def test_too_few_parameters_is_reported_not_raised(project):
    out = analysis.sobol_sensitivity(project, params=["Main product price"], n=8)
    assert out["indices"] is None
    assert "at least two" in out["reason"]


def test_unknown_parameter_raises(project):
    with pytest.raises(Exception):
        analysis.sobol_sensitivity(project, params=["Main product price", "Not a real input"], n=8)


def test_progress_callback_is_called(project):
    seen = []
    analysis.sobol_sensitivity(project, n=8, progress=lambda d, t: seen.append((d, t)))
    assert seen
    assert seen[-1][0] == seen[-1][1]                # finishes at 100 %


def test_chart_builds_and_guards_empty(result):
    fig = charts.sobol_chart(result["indices"], result["meta"])
    assert fig is not None
    assert len(fig.data) == 2                        # S1 and ST series
    assert charts.sobol_chart(None, {}) is None


def test_report_sheet_has_indices_and_method_note(result):
    from tea import report
    sheet = report.sobol_sheet(result)
    assert len(sheet) == len(result["indices"]) + 1   # one row per input plus the method note
    assert sheet.iloc[-1]["Input"] == "Method and settings"
    assert "Saltelli" in sheet.iloc[-1]["Interaction (ST - S1)"]
    assert report.sobol_sheet(None).empty


def test_engine_results_are_untouched_by_the_analysis(project):
    """The analysis must not mutate the project it is given."""
    before = copy.deepcopy(project)
    analysis.sobol_sensitivity(project, n=8)
    assert project == before
