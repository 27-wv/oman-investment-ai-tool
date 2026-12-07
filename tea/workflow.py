"""Project workflow: example groups, clean new project, input validation,
one-click assessment run, and plain-English description of a completed run."""
from __future__ import annotations

import copy
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from . import analysis, charts
from .ai import rule_checks
from .engine import InputError, run
from .model import CASES, PARAMS, get_path, load_case, load_locations, reference_note, set_path

MUSCAT = ZoneInfo("Asia/Muscat")

CASE_GROUPS = {
    "case1": {
        "title": "Case 1 — Integrated Circuit Production Line",
        "blurb": "Textbook example (Sullivan et al. 2019, Ex. 7-18) and the same project at Sohar Industrial City under Omani tax rules.",
        "variants": [("Textbook basis (Sullivan Ex. 7-18)", "case1_ic_line_textbook.json"),
                     ("Sohar Industrial City (Oman tax basis)", "case1_ic_line_oman_sohar.json")],
    },
    "case2": {
        "title": "Case 2 — Formic Acid Plant",
        "blurb": "CO2-to-formic acid plant (Tzitzili et al. 2025): paper basis, Duqm SEZ, and Duqm with incentives.",
        "variants": [("Paper-basis case", "case2_formic_acid_paper.json"),
                     ("Duqm case", "case2_formic_acid_oman_duqm.json"),
                     ("Duqm with incentives", "case2_formic_acid_oman_duqm_incentives.json")],
    },
}

# Reference values shown beside tax inputs (status/source kept in provenance)
TAX_REFERENCES = {
    "tax.cit_rate": ("15 % (3 % only for qualifying small Omani companies)", "PWC_OMAN_RATES"),
    "tax.loss_carryforward_years": ("5 years (no expiry for losses in an exemption period)", "PWC_OMAN_DEDUCTIONS"),
    "tax.vat_rate": ("5 %", "PWC_OMAN_OTHER"),
    "tax.customs_rate": ("5 % of CIF value on non-GCC imports", "PWC_OMAN_OTHER"),
}


def load_example(fname: str) -> dict:
    return load_case(CASES / fname)


def blank_project() -> dict:
    """A clean Oman project: empty project-specific tables, no values carried over
    from any example. General defaults are labelled in provenance notes."""
    D = "Default - change if it does not fit your project"
    p = {
        "meta": {"name": "New project in Oman", "industry": "", "product": "", "location": "custom",
                 "currency": "OMR", "product_unit": "t"},
        "options": {"include_tax": False, "include_financing": False},
        "technical": {"capacity_basis": "annual", "nameplate_capacity": None, "utilization": 1.0,
                      "ramp_up": [], "yield": 1.0, "losses": 0.0, "sell_through": 1.0},
        "timing": {"construction_years": 1, "capex_phasing": [1.0], "start_year": None, "operating_years": None},
        "products": [], "capex": [], "variable_costs": [], "fixed_costs": [],
        "land": {"mode": "lease", "area_m2": None, "lease_rate": None, "purchase_cost": None},
        "working_capital": {"method": "abs", "value": None, "recovery_share": 1.0},
        "startup": {"amount": None, "tax_treatment": "expense"},
        "end_of_life": {"salvage_share": {}, "decommissioning_cost": None},
        "overhaul": {"amount": None, "interval_years": None},
        "other_income": None,
        "escalation": {"product_price": 0.0, "raw_materials": 0.0, "utilities": 0.0, "labour": 0.0,
                       "other_opex": 0.0, "capex": 0.0},
        "tax": {"cit_rate": 0.15, "loss_mode": "carryforward", "loss_carryforward_years": 5,
                "holiday_years": 0, "holiday_eligibility_documented": False, "holiday_losses_indefinite": True,
                "pillar2_in_scope": False, "payment_lag_years": 0, "vat_rate": 0.05,
                "vat_nonrecoverable_share": 0.0, "vat_zero_rated_inputs": False,
                "customs_rate": 0.05, "customs_exempt_capex": False, "customs_exempt_inputs": False},
        "depreciation": {"classes": {}},
        "financing": {"debt_share": None, "interest_rate": None, "tenor_years": None, "grace_years": None,
                      "repayment": "annuity", "upfront_fee": None, "cost_of_equity": None},
        "discount": {"rate": 0.10, "basis": "General default hurdle rate - a project assumption, not an official Oman rate; replace it with your own"},
        "provenance": {
            "technical.utilization": {"status": "user", "source": None, "note": D},
            "technical.yield": {"status": "user", "source": None, "note": D},
            "discount.rate": {"status": "user", "source": None, "note": "Default 10 % - project assumption, not an official Oman rate"},
            "tax.cit_rate": {"status": "verified", "source": "PWC_OMAN_RATES", "note": "Oman reference value"},
            "tax.loss_mode": {"status": "verified", "source": "PWC_OMAN_DEDUCTIONS", "note": "Stand-alone company: losses carried forward"},
            "tax.loss_carryforward_years": {"status": "verified", "source": "PWC_OMAN_DEDUCTIONS", "note": "Oman reference value"},
            "tax.vat_rate": {"status": "verified", "source": "PWC_OMAN_OTHER", "note": "Oman reference value"},
            "tax.customs_rate": {"status": "verified", "source": "PWC_OMAN_OTHER", "note": "Oman reference value"},
        },
        "case_notes": {},
    }
    return p


# Scratch-pad sections that are stored with the project but take no part in the
# calculation, so changing them must not mark the results out of date.
NON_INPUT_SECTIONS = ("capex_estimate",)


def canon(p) -> str:
    if isinstance(p, dict) and any(k in p for k in NON_INPUT_SECTIONS):
        p = {k: v for k, v in p.items() if k not in NON_INPUT_SECTIONS}
    return json.dumps(p, sort_keys=True, default=str)


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------
def _missing(v):
    return v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and not v.strip())


def validate(p: dict) -> list[dict]:
    """Return a list of {section, field, problem}. Empty list = ready to run."""
    out = []

    def add(sec, fld, msg):
        out.append({"Section": sec, "Field": fld, "Problem": msg})

    opts = p.get("options") or {}
    m = p.get("meta", {})
    if _missing(m.get("product_unit")):
        add("Project & location", "Product unit", "Enter the unit of production, e.g. t")
    t = p.get("technical", {})
    if t.get("capacity_basis", "annual") == "hourly":
        for k, lab in (("hourly_rate", "Hourly production rate"), ("hours_per_day", "Operating hours per day"),
                       ("days_per_year", "Operating days per year")):
            if _missing(t.get(k)) or (t.get(k) or 0) <= 0:
                add("Production & timing", lab, "Required and must be greater than 0")
    elif _missing(t.get("nameplate_capacity")) or (t.get("nameplate_capacity") or 0) <= 0:
        add("Production & timing", "Nameplate capacity", "Required and must be greater than 0")
    for k, lab in (("utilization", "Capacity utilisation"), ("yield", "Process yield")):
        if _missing(t.get(k)):
            add("Production & timing", lab, "Required (enter 100 for 100 %)")
    tm = p.get("timing", {})
    if _missing(tm.get("operating_years")) or (tm.get("operating_years") or 0) < 1:
        add("Production & timing", "Operating life", "Required: at least 1 year")
    C = tm.get("construction_years")
    if _missing(C) or C < 1:
        add("Production & timing", "Construction period", "Required: at least 1 year")
    else:
        ph = tm.get("capex_phasing") or []
        if len(ph) != int(C):
            add("Production & timing", "CAPEX phasing", f"Enter {int(C)} value(s), one per construction year, e.g. 0.4, 0.6")
        elif sum(ph) <= 0:
            add("Production & timing", "CAPEX phasing", "Values must add up to more than 0 (normally 1)")
    prods = p.get("products") or []
    mains = [x for x in prods if x.get("is_main")]
    if len(mains) != 1:
        add("Revenue", "Products table", "Add exactly one row with 'Main product?' ticked")
    for x in prods:
        if _missing(x.get("label")):
            add("Revenue", "Products table", "Every product row needs a name")
        if _missing(x.get("price")):
            add("Revenue", f"Price of '{x.get('label') or 'product'}'", "Enter a selling price")
        if not x.get("is_main") and _missing(x.get("ratio_to_main")):
            add("Revenue", f"By-product ratio of '{x.get('label')}'", "Enter units per unit of main product (0 if none)")
    capex = p.get("capex") or []
    if not capex:
        add("Capital & land", "CAPEX table", "Add at least one capital cost item")
    for i in capex:
        if _missing(i.get("label")):
            add("Capital & land", "CAPEX table", "Every capital cost row needs an item name")
        if _missing(i.get("value")):
            add("Capital & land", f"CAPEX value of '{i.get('label') or 'item'}'", "Enter an amount (or fraction for % bases)")
    for v in p.get("variable_costs") or []:
        nm = v.get("label") or "item"
        if _missing(v.get("label")):
            add("Operating costs", "Variable costs table", "Every row needs an item name")
        if _missing(v.get("specific_consumption")):
            add("Operating costs", f"Consumption of '{nm}'", "Enter consumption per unit of product")
        if _missing(v.get("unit_price")):
            add("Operating costs", f"Price of '{nm}'", "Enter the price per consumption unit")
    for f in p.get("fixed_costs") or []:
        nm = f.get("label") or "item"
        if _missing(f.get("label")):
            add("Operating costs", "Fixed costs table", "Every row needs an item name")
        if (f.get("basis") or "abs") == "headcount":
            if _missing(f.get("headcount")) or _missing(f.get("salary")):
                add("Operating costs", f"Headcount/salary of '{nm}'", "Enter headcount and annual salary")
        elif _missing(f.get("value")):
            add("Operating costs", f"Value of '{nm}'", "Enter the annual amount (or fraction of FCI)")
    if opts.get("include_tax", True):
        tx = p.get("tax", {})
        for k, lab in (("cit_rate", "Corporate income tax rate"), ("vat_rate", "VAT rate"),
                       ("customs_rate", "Customs duty rate"), ("loss_carryforward_years", "Loss carry-forward period")):
            if _missing(tx.get(k)):
                add("Taxes & customs", lab, "Required while taxes and customs are switched on")
    if _missing((p.get("discount") or {}).get("rate")):
        add("Financing & discount rate", "Discount rate", "Required to calculate NPV (e.g. 10 for 10 %)")
    if opts.get("include_financing", True):
        fin = p.get("financing", {})
        if _missing(fin.get("debt_share")):
            add("Financing & discount rate", "Debt share", "Required while loan financing is switched on (enter 0 for none)")
        elif (fin.get("debt_share") or 0) > 0:
            if _missing(fin.get("interest_rate")):
                add("Financing & discount rate", "Loan interest rate", "Required when debt share > 0")
            if _missing(fin.get("tenor_years")) or (fin.get("tenor_years") or 0) < 1:
                add("Financing & discount rate", "Repayment period", "At least 1 year when debt share > 0")
    return out


OPTIONAL_ZERO = [
    ("startup.amount", "start-up cost"), ("end_of_life.decommissioning_cost", "decommissioning cost"),
    ("working_capital.value", "working capital"), ("other_income", "other income"),
    ("overhaul.amount", "overhaul cost"), ("overhaul.interval_years", "overhaul interval"),
    ("technical.losses", "process losses"), ("technical.sell_through", None),
    ("escalation.product_price", None), ("escalation.raw_materials", None), ("escalation.utilities", None),
    ("escalation.labour", None), ("escalation.other_opex", None), ("escalation.capex", None),
    ("financing.debt_share", None), ("financing.interest_rate", None), ("financing.tenor_years", None),
    ("financing.grace_years", None), ("financing.upfront_fee", None),
]


def prepare(p: dict):
    """Copy of the inputs ready for the engine: optional amounts left empty are
    used as zero (and listed, so the report can say so)."""
    q = copy.deepcopy(p)
    zeroed = []
    land = q.setdefault("land", {})
    lease_keys = [("area_m2", "land area"), ("lease_rate", "land lease rate")] if land.get("mode", "lease") == "lease" \
        else [("purchase_cost", "land purchase cost")]
    for k, lab in lease_keys:
        if _missing(land.get(k)):
            land[k] = 0.0
            zeroed.append(lab)
    for path, lab in OPTIONAL_ZERO:
        if _missing(get_path(q, path)):
            set_path(q, path, 1.0 if path == "technical.sell_through" else 0.0)
            if lab and (not path.startswith("financing") or (q.get("options") or {}).get("include_financing", True)):
                zeroed.append(lab)
    for sec, keys in (("capex", ("imported_share",)), ("variable_costs", ("imported_share",)),
                      ("products", ("ratio_to_main",))):
        for row in q.get(sec) or []:
            for kk in keys:
                if _missing(row.get(kk)):
                    row[kk] = 0.0
    tax_on = (q.get("options") or {}).get("include_tax", True)
    if tax_on and any(_missing(r.get("dep_class")) for r in q.get("capex") or []):
        zeroed.append("tax depreciation class of new CAPEX rows (Plant & machinery, 15 % declining balance, used)")
    defaults = {"capex": {"basis": "abs", "group": "Other", "dep_class": "equipment", "vatable": False},
                "variable_costs": {"basis": "sales", "esc": "other_opex", "category": "Other variable", "vatable": False},
                "fixed_costs": {"basis": "abs", "esc": "other_opex", "category": "Other fixed", "vatable": False},
                "products": {"is_main": False}}
    for sec, dd in defaults.items():
        for row in q.get(sec) or []:
            for kk, vv in dd.items():
                if _missing(row.get(kk)):
                    row[kk] = vv
    if _missing((q.get("financing") or {}).get("repayment")):
        q["financing"]["repayment"] = "annuity"
    return q, zeroed


# ---------------------------------------------------------------------------
# one-click assessment
# ---------------------------------------------------------------------------
def run_assessment(p: dict, run_id: int, original: dict | None = None) -> dict:
    """Run the engine once on a frozen copy of the inputs and build every
    result, analysis and chart from that same run."""
    q, zeroed = prepare(p)
    res = run(q)
    cur = res.kpi["currency"]; unit = q["meta"].get("product_unit", "unit")
    st = q.get("analysis_settings") or {}
    rng = float(st.get("sensitivity_range", 0.2) or 0.2)
    base, tdf = analysis.tornado(q, 1 - rng, 1 + rng, with_msp=False)
    steps = [1 - rng * f for f in (1, 2 / 3, 1 / 3)] + [1.0] + [1 + rng * f for f in (1 / 3, 2 / 3, 1)]
    spider = analysis.spider(q, steps=steps, metric="NPV")
    if not (q.get("options") or {}).get("include_tax", True):   # no income tax in this run: drop the tax-rate line
        tdf = tdf[tdf["Parameter"] != "Income-tax rate"].reset_index(drop=True)
        spider = spider[spider["Parameter"] != "Income-tax rate"].reset_index(drop=True)
    scen_defs = st.get("scenarios") or analysis.DEFAULT_SCENARIOS
    scdf, _ = analysis.scenarios(q, scen_defs)
    loc_ids = [x for x in load_locations() if x != "custom"]
    inc = bool((q.get("options") or {}).get("include_tax", True) and q["tax"].get("holiday_eligibility_documented"))
    ldf, llogs = analysis.compare_locations(q, loc_ids, inc)
    rt = analysis.rate_table(q)
    group = None
    grp = (q.get("case_notes") or {}).get("compare_group")
    if grp:
        group = analysis.group_comparison(grp)
    figs = {"cf": charts.cashflow_chart(res, cur), "tl": charts.timeline_chart(res, cur),
            "capex": charts.capex_breakdown(res, cur), "opex": charts.opex_breakdown(res, cur),
            "be": charts.breakeven_chart(res, cur, unit),
            "tor": charts.tornado_chart(base, tdf, cur, 1 - rng, 1 + rng),
            "spider": charts.spider_chart(spider, cur, "NPV", unit),
            "sc": charts.scenario_chart(scdf, cur), "loc": charts.location_chart(ldf, cur)}
    return {"id": run_id, "time": datetime.now(MUSCAT).strftime("%Y-%m-%d %H:%M Muscat time"),
            "inputs": q, "original": copy.deepcopy(original) if original else None, "res": res,
            "basis": analysis.basis_rows(q, res), "rate_table": rt, "group": group,
            "tornado": (base, tdf), "spider": spider, "scenarios": scdf, "locations": (ldf, llogs),
            "beu": analysis.npv_breakeven_utilisation(q), "checks": rule_checks(q, res),
            "sobol": None,   # filled in on demand from the Sensitivity tab (see app.sobol_panel)
            "figs": figs, "description": describe_run(q, res, zeroed), "zeroed": zeroed,
            "changes": diff_inputs(prepare(original)[0], q) if original else pd.DataFrame()}


# ---------------------------------------------------------------------------
# plain-English description of the run
# ---------------------------------------------------------------------------
def _pct(x):
    return "n/a" if x is None else f"{x*100:g} %"


def describe_run(p: dict, res, zeroed=None) -> list[str]:
    k = res.kpi; cur = k["currency"]; u = p["meta"].get("product_unit", "unit")
    t, tm, opts = p["technical"], p["timing"], p.get("options") or {}
    locs = load_locations()
    loc = locs.get(p["meta"].get("location", "custom"), {}).get("name", "custom location")
    cap = res.kpi["Sales volume at 100 % utilisation"]
    main = next((x.get("label") for x in p.get("products") or [] if x.get("is_main")), None)
    lines = [f"{p['meta'].get('name', 'Project')}: {p['meta'].get('product') or main or 'main product'} at {loc}. "
             f"Capacity {cap:,.0f} {u}/yr of saleable product at 100 % utilisation; utilisation used "
             f"{_pct(t.get('utilization'))}; construction {tm.get('construction_years')} yr; operation "
             f"{tm.get('operating_years')} yr. All money in {cur}."]
    land = p.get("land") or {}
    if land.get("mode", "lease") == "purchase":
        lines.append(f"Land: purchased for {float(land.get('purchase_cost') or 0):,.0f} {cur} (capital at the start, "
                     f"recovered at {float(land.get('recovery_share', 1.0) or 0)*100:g} % in the final year; not depreciated).")
    elif (land.get("area_m2") or 0) and (land.get("lease_rate") or 0):
        lines.append(f"Land: leased, {float(land['area_m2']):,.0f} m² at {float(land['lease_rate']):,.4g} {cur}/m²/yr = "
                     f"{float(land['area_m2']) * float(land['lease_rate']):,.0f} {cur}/yr, included in fixed operating cost; no land purchase.")
    else:
        lines.append("Land: no land cost entered.")
    if opts.get("include_tax", True):
        tx = p["tax"]
        loss = ("losses credited immediately" if tx.get("loss_mode") == "immediate"
                else f"losses carried forward {tx.get('loss_carryforward_years')} years")
        rn = reference_note(p, "tax.cit_rate")
        note = f" ({rn})" if rn else ""
        hol = int(tx.get("holiday_years") or 0)
        hol_txt = (f"{hol}-year exemption applied (eligibility marked as documented)" if hol and tx.get("holiday_eligibility_documented")
                   else f"{hol}-year exemption available but not applied" if hol else "no exemption")
        lines.append(f"Taxes and customs: included. Income tax used = {_pct(tx.get('cit_rate'))}{note}; {loss}; {hol_txt}; "
                     f"VAT {_pct(tx.get('vat_rate'))} (non-recoverable share {_pct(tx.get('vat_nonrecoverable_share') or 0)}); "
                     f"customs {_pct(tx.get('customs_rate'))} on imported share"
                     + ("; customs exemption on equipment" if tx.get("customs_exempt_capex") else "") + ".")
    else:
        lines.append("Taxes and customs excluded by user assumption: no income tax, VAT, customs duty or tax incentives in this run.")
    if opts.get("include_financing", True) and (p["financing"].get("debt_share") or 0) > 0:
        f = p["financing"]
        lines.append(f"Loan financing: included for the equity view - {_pct(f.get('debt_share'))} debt at {_pct(f.get('interest_rate'))}, "
                     f"{f.get('tenor_years')} yr repayment ({f.get('repayment')}), grace {f.get('grace_years')} yr. "
                     "Project NPV and IRR exclude financing; equity NPV and IRR include it.")
    else:
        lines.append("Loan financing: not included - all-equity project cash flows.")
    rn = reference_note(p, "discount.rate")
    basis = (p["discount"].get("basis") or "").rstrip(". ")
    lines.append(f"Discount rate used: {_pct(p['discount'].get('rate'))} nominal"
                 + (" after tax" if opts.get("include_tax", True) else " (taxes excluded)")
                 + (f" ({rn})" if rn else "") + (f". Basis: {basis}" if basis else "") + ".")
    if zeroed:
        lines.append("Left empty, so zero (or the stated default) was used: " + "; ".join(zeroed) + ".")
    return lines


def _eq(a, b):
    num = (int, float)
    if isinstance(a, num) and isinstance(b, num) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))
    return canon(a) == canon(b)


def diff_inputs(original: dict | None, current: dict) -> pd.DataFrame:
    """Inputs whose value differs from the original example (scalar inputs and table rows)."""
    if not original:
        return pd.DataFrame(columns=["Input", "Original value", "Value used in this run"])
    rows = []
    for path, label, *_ in PARAMS:
        a, b = get_path(original, path), get_path(current, path)
        if not _eq(a, b) and not (a in (None, "", []) and b in (None, "", [])):
            rows.append({"Input": label, "Original value": _show(a), "Value used in this run": _show(b)})
    for sec, key in (("products", "price"), ("capex", "value"), ("variable_costs", "unit_price"), ("fixed_costs", "value")):
        oa = {i.get("label"): i for i in original.get(sec, [])}
        cb = {i.get("label"): i for i in current.get(sec, [])}
        for lab in sorted(set(oa) | set(cb), key=str):
            if lab not in cb:
                rows.append({"Input": f"{sec}: {lab}", "Original value": "row present", "Value used in this run": "row deleted"})
            elif lab not in oa:
                rows.append({"Input": f"{sec}: {lab}", "Original value": "-", "Value used in this run": "row added"})
            else:
                diffs = [c for c in set(oa[lab]) | set(cb[lab]) if c not in ("status", "note", "source")
                         and not _eq(oa[lab].get(c), cb[lab].get(c))
                         and not (oa[lab].get(c) in (None, "", 0, 0.0, False) and cb[lab].get(c) in (None, "", 0, 0.0, False))]
                for c in sorted(diffs):
                    rows.append({"Input": f"{sec}: {lab} - {c}", "Original value": _show(oa[lab].get(c)),
                                 "Value used in this run": _show(cb[lab].get(c))})
    oo, co = original.get("options") or {}, current.get("options") or {}
    for k, lab in (("include_tax", "Include taxes and customs"), ("include_financing", "Include loan financing")):
        if oo.get(k, True) != co.get(k, True):
            rows.append({"Input": lab, "Original value": "on" if oo.get(k, True) else "off",
                         "Value used in this run": "on" if co.get(k, True) else "off"})
    return pd.DataFrame(rows, columns=["Input", "Original value", "Value used in this run"])


def _show(v):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, float)):
        return f"{v:,.0f}" if abs(v) >= 1000 and float(v).is_integer() else f"{v:,.2f}" if abs(v) >= 1000 else f"{v:.6g}"
    if isinstance(v, (list, dict)):
        return json.dumps(v)
    return "" if v is None else str(v)


def plain(v, kind):
    """Plain-English text for indicators that do not exist."""
    if v is not None:
        return None
    return {"payback": "Investment not recovered during the project life",
            "irr": "Not defined: the cash flows do not change sign",
            "msp": "No selling price gives NPV = 0 within the search range",
            "equity": "No loan financing included",
            "breakeven": "Not reached: price does not exceed variable cost"}.get(kind, "Not available")
