"""Sensitivity, scenario and location analyses built on engine.run()."""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from .engine import InputError, run
from .model import apply_location, load_locations


def _scale_main_price(p, m):
    for x in p["products"]:
        if x.get("is_main"):
            x["price"] *= m


def _scale_capex(p, m):
    for i in p.get("capex", []):
        if (i.get("basis") or "abs") == "abs":
            i["value"] *= m


def _scale_var(p, m, cat=None):
    for v in p.get("variable_costs", []):
        if cat is None or v.get("category") == cat:
            v["unit_price"] *= m


def _scale_fixed(p, m):
    for f in p.get("fixed_costs", []):
        if f.get("basis") == "headcount":
            f["salary"] *= m
        else:
            f["value"] *= m


def _scale_util(p, m):
    p["technical"]["utilization"] = min(1.0, p["technical"]["utilization"] * m)


def _scale_rate(p, m):
    p["discount"]["rate"] *= m


def _scale_tax(p, m):
    p["tax"]["cit_rate"] = min(1.0, p["tax"]["cit_rate"] * m)


def _scale_life(p, m):
    p["timing"]["operating_years"] = max(1, round(p["timing"]["operating_years"] * m))


SENS_PARAMS = {
    "Main product price": _scale_main_price,
    "Fixed capital (CAPEX)": _scale_capex,
    "Raw materials & other variable costs": lambda p, m: _scale_var(p, m),
    "Fixed operating costs": _scale_fixed,
    "Capacity utilisation": _scale_util,
    "Discount rate": _scale_rate,
    "Income-tax rate": _scale_tax,
    "Electricity tariff": lambda p, m: _scale_var(p, m, "Electricity"),
    "Natural gas price": lambda p, m: _scale_var(p, m, "Natural gas"),
    "Operating life": _scale_life,
}


def applicable_params(p):
    cats = {v.get("category") for v in p.get("variable_costs", [])}
    out = []
    for name in SENS_PARAMS:
        if name == "Electricity tariff" and "Electricity" not in cats:
            continue
        if name == "Natural gas price" and "Natural gas" not in cats:
            continue
        if name == "Raw materials & other variable costs" and not p.get("variable_costs"):
            continue
        if name == "Fixed operating costs" and not p.get("fixed_costs"):
            continue
        out.append(name)
    return out


def _metrics(p, with_msp=True):
    r = run(p, compute_msp=with_msp)
    k = r.kpi
    return {"NPV": k["NPV (project, after tax)"], "IRR": k["IRR (project, after tax)"],
            "MSP": k.get("Minimum selling price (NPV = 0)")}


def tornado(p, low=0.8, high=1.2, params=None, with_msp=True):
    base = _metrics(p, with_msp)
    rows = []
    for name in params or applicable_params(p):
        out = {"Parameter": name}
        for tag, m in (("Low", low), ("High", high)):
            q = copy.deepcopy(p)
            SENS_PARAMS[name](q, m)
            try:
                met = _metrics(q, with_msp and name != "Main product price")
            except InputError as exc:
                met = {"NPV": None, "IRR": None, "MSP": None}
                out[f"{tag} note"] = str(exc)
            for key, v in met.items():
                out[f"{key} ({tag.lower()})"] = v
        rows.append(out)
    df = pd.DataFrame(rows)
    df["NPV swing"] = (df["NPV (high)"] - df["NPV (low)"]).abs()
    return base, df.sort_values("NPV swing", ascending=True)


def spider(p, params=None, steps=(0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3), metric="NPV"):
    rows = []
    for name in params or applicable_params(p):
        for m in steps:
            q = copy.deepcopy(p)
            SENS_PARAMS[name](q, m)
            try:
                met = _metrics(q, metric == "MSP" and name != "Main product price")
                rows.append({"Parameter": name, "Change (%)": round((m - 1) * 100), metric: met[metric]})
            except InputError:
                rows.append({"Parameter": name, "Change (%)": round((m - 1) * 100), metric: None})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Global (variance-based) sensitivity: Sobol indices via SALib
#
# The tornado and spider charts above are LOCAL: one input is moved at a time
# and every other input stays at its base value. Sobol indices are GLOBAL: all
# inputs vary together over their ranges, so the result also shows how much of
# the spread in NPV comes from interactions between inputs.
#
#   S1  first-order index  - share of the variance of NPV explained by that
#                            input on its own.
#   ST  total-order index  - share explained by that input on its own plus all
#                            of its interactions with the other inputs.
#   ST - S1 is therefore the part that only appears in combination with others,
#   and the S1 values sum to less than 1 when interactions matter.
#
# Reference: Saltelli et al. (2010); SALib (Herman and Usher, 2017).
# ---------------------------------------------------------------------------

# "Operating life" is excluded by default: _scale_life rounds the result to a
# whole number of years, so the model output is a step function of that input
# and the variance-based indices become noisy and hard to read.
SOBOL_EXCLUDE_BY_DEFAULT = ("Operating life",)


def sobol_params(p):
    """Parameters offered for the Sobol analysis, in tornado-chart order."""
    return [x for x in applicable_params(p) if x not in SOBOL_EXCLUDE_BY_DEFAULT]


def sobol_sensitivity(p, params=None, rng=0.2, n=128, seed=42, metric="NPV",
                      calc_second_order=False, progress=None):
    """Variance-based (Sobol) sensitivity of `metric` to the same multipliers the
    tornado chart uses.

    Each selected parameter is multiplied by a factor drawn uniformly from
    [1 - rng, 1 + rng] - the same range as the tornado and spider charts - and
    all parameters are varied together.

    Parameters
    ----------
    p : dict             project inputs (already passed through workflow.prepare)
    params : list | None parameter names; defaults to sobol_params(p)
    rng : float          half-width of the multiplier range (0.2 = +/-20 %)
    n : int              SALib base sample size; model runs = n * (d + 2)
                         with calc_second_order False, n * (2d + 2) with True
    seed : int           fixed so the same inputs always give the same indices
    metric : str         "NPV", "IRR" or "MSP"
    progress : callable  optional progress(done, total) for the UI

    Returns
    -------
    dict with keys:
        indices   DataFrame [Parameter, S1, S1 conf, ST, ST conf, Interaction]
        meta      dict (runs, failed, n, rng, seed, metric, params, second_order)
        reason    str - why there is no result (then indices is None)
    """
    from SALib.analyze import sobol as sobol_analyze
    from SALib.sample import sobol as sobol_sample

    names = list(params if params is not None else sobol_params(p))
    meta = {"n": int(n), "range": float(rng), "seed": int(seed), "metric": metric,
            "parameters": names, "second_order": bool(calc_second_order), "runs": 0, "failed": 0}
    if len(names) < 2:
        return {"indices": None, "meta": meta,
                "reason": "Sobol analysis needs at least two varying inputs; this project has "
                          f"{len(names)}."}
    bad = [x for x in names if x not in SENS_PARAMS]
    if bad:
        raise InputError(f"Unknown sensitivity parameter(s): {', '.join(bad)}")

    problem = {"num_vars": len(names), "names": names,
               "bounds": [[1.0 - rng, 1.0 + rng]] * len(names)}
    X = sobol_sample.sample(problem, int(n), calc_second_order=calc_second_order, seed=int(seed))
    total = len(X)
    meta["runs"] = total

    Y = np.full(total, np.nan)
    for i, row in enumerate(X):
        q = copy.deepcopy(p)
        try:
            for name, m in zip(names, row):
                SENS_PARAMS[name](q, float(m))
            r = run(q, compute_msp=(metric == "MSP"))
            v = {"NPV": r.kpi["NPV (project, after tax)"],
                 "IRR": r.kpi["IRR (project, after tax)"],
                 "MSP": r.kpi.get("Minimum selling price (NPV = 0)")}[metric]
            Y[i] = np.nan if v is None else float(v)
        except (InputError, KeyError, ValueError, ZeroDivisionError):
            Y[i] = np.nan
        if progress is not None and (i % 25 == 0 or i == total - 1):
            progress(i + 1, total)

    ok = np.isfinite(Y)
    meta["failed"] = int((~ok).sum())
    if ok.sum() < 0.5 * total:
        return {"indices": None, "meta": meta,
                "reason": f"{meta['failed']} of {total} sample runs did not produce a {metric} "
                          "(the model failed or the indicator is undefined over much of the range), "
                          "so the indices would not be meaningful."}
    if meta["failed"]:
        # SALib needs a complete matrix; fill the gaps with the median so the
        # sample layout stays intact. The count is reported beside the chart.
        Y[~ok] = float(np.median(Y[ok]))
    if float(np.ptp(Y)) == 0.0:
        return {"indices": None, "meta": meta,
                "reason": f"{metric} did not change over the sampled range, so no input can be "
                          "credited with any of the variance."}

    Si = sobol_analyze.analyze(problem, Y, calc_second_order=calc_second_order,
                               seed=int(seed), print_to_console=False)
    df = pd.DataFrame({"Parameter": names,
                       "S1": Si["S1"], "S1 conf": Si["S1_conf"],
                       "ST": Si["ST"], "ST conf": Si["ST_conf"]})
    df["Interaction (ST - S1)"] = (df["ST"] - df["S1"]).clip(lower=0)
    meta["sum_S1"] = float(np.nansum(Si["S1"]))
    meta["mean"] = float(np.mean(Y))
    meta["std"] = float(np.std(Y))
    return {"indices": df.sort_values("ST", ascending=True).reset_index(drop=True),
            "meta": meta, "reason": ""}


DEFAULT_SCENARIOS = {
    # user-defined multipliers (status: user assumption, not forecasts)
    "Optimistic": {"Main product price": 1.10, "Fixed capital (CAPEX)": 0.90,
                   "Raw materials & other variable costs": 0.95, "Fixed operating costs": 0.95,
                   "Capacity utilisation": 1.05},
    "Realistic": {},
    "Pessimistic": {"Main product price": 0.90, "Fixed capital (CAPEX)": 1.20,
                    "Raw materials & other variable costs": 1.10, "Fixed operating costs": 1.10,
                    "Capacity utilisation": 0.85},
}


def scenarios(p, defs=None):
    defs = defs or DEFAULT_SCENARIOS
    rows, results = [], {}
    for name, mults in defs.items():
        q = copy.deepcopy(p)
        for param, m in mults.items():
            SENS_PARAMS[param](q, m)
        r = run(q)
        results[name] = r
        k = r.kpi
        rows.append({"Scenario": name, "NPV": k["NPV (project, after tax)"], "IRR": k["IRR (project, after tax)"],
                     "MSP": k["Minimum selling price (NPV = 0)"],
                     "Simple payback (yr from start of operation)": k["Simple payback (years from start of operation)"],
                     "TCI": k["TCI (as spent, escalated)"], "ROI": k["ROI (average annual net profit / TCI)"],
                     "Assumptions": ", ".join(f"{a} ×{b:g}" for a, b in mults.items()) or "base inputs"})
    return pd.DataFrame(rows), results


def compare_locations(p, loc_ids=None, incentives_documented=False, logistics_adj=None):
    """logistics_adj: optional {location_id: extra cost per unit sold} entered by
    the user (no verified location-specific logistics data are bundled)."""
    locs = load_locations()
    rows, logs = [], {}
    for lid in loc_ids or [x for x in locs if x != "custom"]:
        q, log = apply_location(p, lid, incentives_documented)
        adj = (logistics_adj or {}).get(lid)
        if adj:
            q.setdefault("variable_costs", []).append(
                {"label": "Location logistics adjustment (user)", "category": "Logistics",
                 "specific_consumption": 1.0, "unit_price": float(adj), "basis": "sales",
                 "esc": "other_opex", "vatable": False, "status": "user"})
            log.append(("Logistics adjustment per unit sold", adj, "user"))
        r = run(q)
        k = r.kpi
        missing = [a for a, b, c in log if isinstance(b, str) and b.startswith("no verified")]
        rows.append({"Location": locs[lid]["name"], "id": lid, "Zone type": locs[lid]["zone_type"],
                     "NPV": k["NPV (project, after tax)"], "IRR": k["IRR (project, after tax)"],
                     "MSP": k["Minimum selling price (NPV = 0)"],
                     "Unit cash cost": k["Unit cash production cost"],
                     "Simple payback (yr from start of operation)": k["Simple payback (years from start of operation)"],
                     "Tax exemption applied (yr)": q["tax"]["holiday_years"] if q["tax"]["holiday_eligibility_documented"] else 0,
                     "Inputs without verified location data": "; ".join(missing) or "-"})
        logs[lid] = log
    return pd.DataFrame(rows), logs


def npv_breakeven_utilisation(p):
    """Utilisation at which project NPV = 0 (None if not within 0-100 %)."""
    def f(u):
        q = copy.deepcopy(p)
        q["technical"]["utilization"] = u
        return run(q, compute_msp=False).kpi["NPV (project, after tax)"]
    lo, hi = 1e-4, 1.0
    if f(hi) < 0:
        return None
    if f(lo) > 0:
        return 0.0
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if f(m) > 0:
            hi = m
        else:
            lo = m
    return 0.5 * (lo + hi)


# ---------------------------------------------------------------------------
# Hurdle-rate sensitivity, basis of results, and grouped case comparison
# ---------------------------------------------------------------------------
DEFAULT_RATES = (0.07, 0.08, 0.088, 0.10)
ESC_NAMES = {"raw_materials": "raw materials", "utilities": "utilities", "labour": "labour",
             "other_opex": "other OPEX", "capex": "CAPEX"}
CRITERION = "Accept if project NPV >= 0 at the hurdle rate (equivalently IRR >= hurdle rate)"


def _npv_from_cf(cf, rate):
    """NPV recomputed directly from the displayed cash-flow column (independent of the engine's KPI)."""
    import numpy as np
    v = np.asarray(cf["Project net cash flow"], dtype=float)
    k = np.asarray(cf["k (end of year)"], dtype=float)
    return float((v / (1 + rate) ** k).sum())


def rate_table(p, rates=DEFAULT_RATES, with_msp=True):
    """Project NPV, IRR and MSP at several hurdle rates (all other inputs unchanged), with a
    cross-check of each NPV and the IRR against the cash-flow table."""
    rows = []
    named = {round(s["rate"], 6): s["name"] for s in (p.get("rate_scenarios") or [])}
    base_rate = p["discount"]["rate"]
    all_rates = sorted(set([round(r, 6) for r in rates] + list(named) + [round(base_rate, 6)]))
    for r in all_rates:
        q = copy.deepcopy(p); q["discount"]["rate"] = r
        res = run(q, compute_msp=with_msp); k = res.kpi
        npv_cf = _npv_from_cf(res.cf, r)
        irr = k["IRR (project, after tax)"]
        irr_chk = abs(_npv_from_cf(res.cf, irr)) if irr is not None else None
        label = []
        if abs(r - base_rate) < 1e-9:
            label.append("Base case")
        if r in named:
            label.append(named[r])
        rows.append({"Hurdle rate": r, "Run": " / ".join(label) or "Sensitivity",
                     "Project NPV": k["NPV (project, after tax)"], "IRR": irr,
                     "Meets criterion (NPV >= 0)": "Yes" if k["NPV (project, after tax)"] >= 0 else "No",
                     "MSP (NPV = 0)": k.get("Minimum selling price (NPV = 0)"),
                     "Check: NPV from cash-flow table": npv_cf,
                     "Check: |NPV at IRR|": irr_chk,
                     "Check passed": abs(npv_cf - k["NPV (project, after tax)"]) < 1e-6 * max(1, abs(npv_cf)) + 1e-6
                                     and (irr_chk is None or irr_chk < 1.0)})
    return pd.DataFrame(rows)


def _refnote(p, path):
    from .model import reference_note
    return reference_note(p, path)


def basis_rows(p, res):
    """The assumptions a reader needs beside the headline result."""
    t, fin, tim, esc = p["tax"], p.get("financing", {}), p["timing"], p.get("escalation", {})
    cur = p["meta"].get("currency", "")
    loss = ("losses credited immediately (negative tax)" if t.get("loss_mode") == "immediate"
            else f"losses carried forward {t.get('loss_carryforward_years', 5)} years"
                 + ("; losses in the exemption period without expiry"
                    if t.get("holiday_losses_indefinite", True) and t.get("holiday_years") and t.get("holiday_eligibility_documented") else ""))
    hy = int(t.get("holiday_years") or 0)
    if hy and t.get("holiday_eligibility_documented"):
        hol = f"{hy}-year exemption APPLIED (eligibility marked as documented)"
    elif hy:
        hol = f"{hy}-year exemption available but NOT applied (eligibility not documented)"
    else:
        hol = "none"
    ds = float(fin.get("debt_share") or 0)
    cfb = ("Project (unlevered) after-tax cash flows; financing excluded" +
           (f". Equity view with {ds*100:.0f} % debt shown separately (cost of equity {float(fin.get('cost_of_equity') or p['discount']['rate'])*100:.1f} %)" if ds > 0
            else ". No debt, so project and equity cash flows are the same"))
    duty = "exempt" if t.get("customs_exempt_capex") else f"{float(t.get('customs_rate') or 0)*100:g} % on imported share"
    opts = p.get("options") or {}
    tax_on, fin_on = opts.get("include_tax", True), opts.get("include_financing", True)
    if not tax_on:
        cfb = cfb.replace("after-tax", "before-tax (taxes switched off)")
    if not fin_on:
        cfb = ("Project (unlevered) " + ("after-tax" if tax_on else "before-tax") + " cash flows. "
               "Loan financing switched off: no debt, interest, fees or repayments")
    land = p.get("land") or {}
    if land.get("mode", "lease") == "purchase":
        land_txt = f"Purchased: {float(land.get('purchase_cost') or 0):,.0f} {cur} at the start, not depreciated"
    elif (land.get("area_m2") or 0) and (land.get("lease_rate") or 0):
        land_txt = (f"Leased: {float(land['area_m2']):,.0f} m2 x {float(land['lease_rate']):,.4g} {cur}/m2/yr = "
                    f"{float(land['area_m2']) * float(land['lease_rate']):,.0f} {cur}/yr (operating cost); no purchase")
    else:
        land_txt = "No land cost entered"
    if tax_on:
        tax_rows = [
            ("Income tax", f"{float(t.get('cit_rate') or 0)*100:g} %"
             + (f" ({_refnote(p, 'tax.cit_rate')})" if _refnote(p, "tax.cit_rate") else "") + f"; {loss}"),
            ("Tax exemption", hol),
            ("Customs on capital goods / VAT", f"{duty}; VAT {float(t.get('vat_rate') or 0)*100:g} %, non-recoverable share {float(t.get('vat_nonrecoverable_share') or 0)*100:g} %"
                                              + (" (inputs zero-rated)" if t.get("vat_zero_rated_inputs") else ""))]
    else:
        tax_rows = [("Taxes and customs", "Taxes and customs excluded by user assumption: no income tax, VAT, customs duty or incentives")]
    return pd.DataFrame([
        ("Discount (hurdle) rate", f"{p['discount']['rate']*100:g} % nominal after tax"),
        ("Basis of the rate", (p["discount"].get("basis") or "-")
         + (f" ({_refnote(p, 'discount.rate')})" if _refnote(p, "discount.rate") else "")),
        ("Acceptance criterion", CRITERION),
        ("Cash-flow basis", cfb),
        *tax_rows,
        ("Land", land_txt),
        ("Escalation", f"product price {float(esc.get('product_price') or 0)*100:.1f} %/yr; "
                       + ", ".join(f"{ESC_NAMES.get(k, k)} {float(v or 0)*100:.1f} %" for k, v in esc.items() if k != "product_price")),
        ("Construction / operation", f"{tim.get('construction_years')} yr construction; {tim.get('operating_years')} yr operation"),
        ("Currency", cur),
    ], columns=["Assumption", "Value used"])


def group_comparison(group, rates=DEFAULT_RATES):
    """All cases with case_notes.compare_group == group, at the same hurdle rates."""
    from .model import list_cases, load_case
    runs, assum = [], []
    for f in list_cases():
        p = load_case(f)
        if (p.get("case_notes") or {}).get("compare_group") != group:
            continue
        lab = p["case_notes"].get("run_label", p["meta"]["name"])
        rt = rate_table(p, rates, with_msp=False)
        for _, r in rt.iterrows():
            runs.append({"Run": lab, "Hurdle rate": r["Hurdle rate"], "Project NPV": r["Project NPV"], "IRR": r["IRR"],
                         "Meets criterion": r["Meets criterion (NPV >= 0)"], "Check passed": r["Check passed"]})
        b = dict(basis_rows(p, run(p, compute_msp=False)).values.tolist())
        assum.append({"Run": lab, "Income tax": b["Income tax"], "Tax exemption": b["Tax exemption"],
                      "Customs / VAT": b["Customs on capital goods / VAT"], "Escalation": b["Escalation"],
                      "Construction": b["Construction / operation"]})
    order = {"Paper-basis case": 0, "Duqm case": 1, "Duqm with incentives": 2}
    R, A = pd.DataFrame(runs), pd.DataFrame(assum)
    if len(R):
        R = R.sort_values(["Run", "Hurdle rate"], key=lambda s: s.map(order).fillna(9) if s.name == "Run" else s, kind="stable")
        A = A.sort_values("Run", key=lambda s: s.map(order).fillna(9), kind="stable")
    return R.reset_index(drop=True), A.reset_index(drop=True)
