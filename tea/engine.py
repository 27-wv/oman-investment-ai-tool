"""Deterministic techno-economic calculation engine.

Conventions (documented in docs/METHODS.md):
* Discrete annual periods, end-of-year cash-flow convention (Sullivan et al.,
  2019, Ch. 4). Index k = 0 is the end of the first construction year.
* Construction lasts C >= 1 years (k = 0 .. C-1). With C = 1 all capital is
  spent at k = 0, which is the textbook "time zero" convention.
* Operating year j (1..N) occurs at k = C - 1 + j. The last cash-flow year is
  T = C - 1 + N (plus one extra year if income tax is paid with a one-year lag).
* Working capital and start-up costs occur at k = C - 1 (just before the first
  operating year); working capital and land are recovered at k = T.
* All input prices and costs are in base-year money (money of k = 0) and are
  escalated by (1 + e)^k with category-specific escalation rates. With all
  escalation rates set to zero the analysis is in constant (real) money and
  the discount rate should then be a real rate.
* Project (unlevered) cash flows exclude interest and loan flows, so that the
  cost of debt is not double counted when discounting at a WACC/MARR
  (Sullivan et al., 2019, Sec. 7.9). Equity (levered) cash flows include loan
  draws, interest (tax-deductible), fees and principal, and are discounted at
  the cost of equity.
* Income tax follows Sullivan et al. (2019) Eq. 7-18 to 7-21:
  T_k = -t (R_k - E_k - d_k), with gains/losses on disposal taxed as ordinary
  income. Losses are either credited immediately (firm-level view, textbook
  convention) or carried forward with expiry (stand-alone project view, Oman
  Income Tax Law: 5 years; unlimited for losses incurred in an exemption
  period).
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .depreciation import schedule as dep_schedule

DEFAULT_DEP_CLASSES = {
    "equipment": {"label": "Plant & machinery (Oman pool 3, 15 % DB)", "method": "db", "rate": 0.15},
    "heavy": {"label": "Heavy machinery, vehicles, computers (Oman pool 1, 33.33 % DB)", "method": "db", "rate": 0.3333},
    "buildings": {"label": "Permanent buildings (Oman SL 4 %/yr)", "method": "sl", "rate": 0.04},
    "industrial_buildings": {"label": "Industrial buildings (Oman SL, double rate 8 %/yr)", "method": "sl", "rate": 0.08},
    "infrastructure": {"label": "Pipelines, roads, jetties (Oman SL 10 %/yr)", "method": "sl", "rate": 0.10},
    "land": {"label": "Land (not depreciable)", "method": "none"},
    "expense": {"label": "Expensed when incurred", "method": "expense"},
}

ESC_KEYS = ("product_price", "raw_materials", "utilities", "labour", "other_opex", "capex")


class InputError(ValueError):
    """Raised for invalid or missing inputs; message is shown to the user."""


@dataclass
class Result:
    cf: pd.DataFrame
    kpi: dict
    trace: dict
    warnings: list = field(default_factory=list)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _num(x, name, lo=None, hi=None, allow_none=False):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        if allow_none:
            return None
        raise InputError(f"Missing value: {name}")
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise InputError(f"Not a number: {name} = {x!r}")
    if lo is not None and v < lo:
        raise InputError(f"{name} = {v} is below the allowed minimum {lo}")
    if hi is not None and v > hi:
        raise InputError(f"{name} = {v} is above the allowed maximum {hi}")
    return v


def npv(rate, cfs):
    return float(sum(c / (1 + rate) ** k for k, c in enumerate(cfs)))


def irr(cfs, lo=-0.99, hi=10.0):
    """IRR by bracketing + bisection. Returns None if no sign change or
    no unique root in the bracket (multiple-IRR risk is flagged)."""
    cfs = list(cfs)
    if not (any(c > 0 for c in cfs) and any(c < 0 for c in cfs)):
        return None
    grid = np.concatenate([np.linspace(lo, 0, 50, endpoint=False), np.linspace(0, hi, 400)])
    vals = [npv(r, cfs) for r in grid]
    roots = []
    for i in range(len(grid) - 1):
        if vals[i] == 0:
            roots.append(grid[i])
        elif vals[i] * vals[i + 1] < 0:
            a, b = grid[i], grid[i + 1]
            fa = vals[i]
            for _ in range(200):
                m = 0.5 * (a + b)
                fm = npv(m, cfs)
                if fa * fm <= 0:
                    b = m
                else:
                    a, fa = m, fm
            roots.append(0.5 * (a + b))
    if not roots:
        return None
    # choose the root closest to zero-from-above (conventional investment)
    pos = [r for r in roots if r > -0.99]
    return float(min(pos, key=lambda r: abs(r))) if pos else None


def payback(cfs, discount_rate=None):
    """Years from k = 0 until cumulative (discounted) cash flow turns >= 0,
    linearly interpolated within the year. None if never recovered."""
    cum = 0.0
    prev = 0.0
    for k, c in enumerate(cfs):
        v = c / (1 + discount_rate) ** k if discount_rate is not None else c
        prev = cum
        cum += v
        if k > 0 and cum >= 0 and prev < 0:
            return (k - 1) + (-prev) / v
    return None


def crf(i, n):
    if i == 0:
        return 1.0 / n
    return i * (1 + i) ** n / ((1 + i) ** n - 1)


# --------------------------------------------------------------------------
# main model
# --------------------------------------------------------------------------

def effective_inputs(p: dict) -> dict:
    """Apply the project's on/off switches. Draft values entered while a switch
    is OFF stay in the project file but have no effect on the calculation."""
    q = copy.deepcopy(p)
    opts = q.get("options") or {}
    if not opts.get("include_tax", True):
        q["tax"] = dict(q.get("tax") or {}, cit_rate=0.0, vat_rate=0.0, vat_nonrecoverable_share=0.0,
                        customs_rate=0.0, holiday_years=0, holiday_eligibility_documented=False,
                        pillar2_in_scope=False, payment_lag_years=0, customs_exempt_capex=False,
                        customs_exempt_inputs=False, vat_zero_rated_inputs=False)
    if not opts.get("include_financing", True):
        q["financing"] = dict(q.get("financing") or {}, debt_share=0.0, interest_rate=0.0, tenor_years=0,
                              grace_years=0, upfront_fee=0.0)
    return q


def run(p: dict, *, compute_msp: bool = True) -> Result:
    p = effective_inputs(p)
    warn = []
    tech, tim, fin, tax = p["technical"], p["timing"], p["financing"], p["tax"]
    esc = {k: 0.0 for k in ESC_KEYS}
    esc.update({k: float(v) for k, v in p.get("escalation", {}).items() if k in ESC_KEYS and v is not None})

    C = int(_num(tim.get("construction_years", 1), "Construction period (years)", 1, 10))
    N = int(_num(tim.get("operating_years"), "Operating years", 1, 60))
    lag = int(_num(tax.get("payment_lag_years", 0), "Tax payment lag", 0, 1))
    T = C - 1 + N
    K = T + 1 + lag                      # number of cash-flow points
    ks = np.arange(K)
    op_k = {j: C - 1 + j for j in range(1, N + 1)}
    j_of_k = {k: k - (C - 1) for k in ks if C <= k <= T}

    def e(key, k):
        return (1 + esc[key]) ** k

    # ---------------- production -----------------------------------------
    if tech.get("capacity_basis", "annual") == "hourly":
        cap = _num(tech.get("hourly_rate"), "Hourly production rate", 0) * \
            _num(tech.get("hours_per_day"), "Operating hours per day", 0, 24) * \
            _num(tech.get("days_per_year"), "Operating days per year", 0, 366)
    else:
        cap = _num(tech.get("nameplate_capacity"), "Nameplate capacity", 0)
    if cap <= 0:
        raise InputError("Plant capacity must be greater than zero")
    util = _num(tech.get("utilization", 1.0), "Capacity utilization", 0, 1.0)
    yld = _num(tech.get("yield", 1.0), "Process yield", 0.0001, 1.0)
    loss = _num(tech.get("losses", 0.0), "Losses after production", 0, 0.99)
    sell = _num(tech.get("sell_through", 1.0), "Share of marketable output sold", 0, 1.0)
    ramp = [float(x) for x in (tech.get("ramp_up") or [])]
    for r in ramp:
        if not 0 <= r <= 1:
            raise InputError("Ramp-up fractions must be between 0 and 1")

    def ramp_j(j):
        return ramp[j - 1] if j - 1 < len(ramp) else 1.0

    gross = np.zeros(K); sales = np.zeros(K)
    for k, j in j_of_k.items():
        gross[k] = cap * util * ramp_j(j)
        sales[k] = gross[k] * yld * (1 - loss) * sell
    sales_full = cap * util * yld * (1 - loss) * sell        # steady state
    sales_at_100 = cap * yld * (1 - loss) * sell             # 100 % utilization

    # ---------------- products & revenue ---------------------------------
    prods = p.get("products") or []
    mains = [x for x in prods if x.get("is_main")]
    if len(mains) != 1:
        raise InputError("Define exactly one main product")
    main = mains[0]
    p_main = _num(main.get("price"), f"Selling price of {main.get('label', 'main product')}", 0)
    rev_main = np.array([sales[k] * p_main * e("product_price", k) for k in ks])
    rev_by = np.zeros(K)
    byprod_rev_per_unit = 0.0
    for b in prods:
        if b.get("is_main"):
            continue
        ratio = _num(b.get("ratio_to_main") or 0, f"By-product ratio ({b.get('label')})", 0)
        price = _num(b.get("price", 0), f"By-product price ({b.get('label')})", 0)
        byprod_rev_per_unit += ratio * price
        rev_by += np.array([sales[k] * ratio * price * e("product_price", k) for k in ks])
    other_inc_base = _num(p.get("other_income", 0) or 0, "Other project income", 0)
    other_inc = np.array([other_inc_base * e("product_price", k) if C <= k <= T else 0 for k in ks])
    revenue = rev_main + rev_by + other_inc

    # ---------------- tax/VAT/customs parameters -------------------------
    t_rate = _num(tax.get("cit_rate"), "Corporate income tax rate", 0, 1)
    vat = _num(tax.get("vat_rate", 0), "VAT rate", 0, 1)
    vat_nr = _num(tax.get("vat_nonrecoverable_share", 0), "Non-recoverable share of input VAT", 0, 1)
    duty = _num(tax.get("customs_rate", 0), "Customs duty rate", 0, 1)
    duty_exempt_capex = bool(tax.get("customs_exempt_capex", False))
    duty_exempt_inputs = bool(tax.get("customs_exempt_inputs", False))
    if tax.get("vat_zero_rated_inputs"):
        vat_nr = 0.0

    # ---------------- CAPEX -----------------------------------------------
    items = p.get("capex") or []
    eq_base = sum(_num(i.get("value"), f"CAPEX {i.get('label')}", 0) for i in items
                  if (i.get("basis") or "abs") == "abs" and i.get("group") == "Equipment")
    rows = []
    for i in items:
        if (i.get("basis") or "abs") == "abs":
            amt = _num(i.get("value"), f"CAPEX {i.get('label')}", 0)
        elif i["basis"] == "pct_equipment":
            amt = _num(i.get("value"), f"CAPEX {i.get('label')} (% of equipment)", 0, 10) * eq_base
        else:
            amt = None
        rows.append([i, amt])
    direct = sum(a for _, a in rows if a is not None)
    for r in rows:
        if r[1] is None:
            if r[0].get("basis") != "pct_direct":
                raise InputError(f"Unknown CAPEX basis {r[0].get('basis')!r}")
            r[1] = _num(r[0].get("value"), f"CAPEX {r[0].get('label')} (% of direct)", 0, 5) * direct
    dep_classes = copy.deepcopy(DEFAULT_DEP_CLASSES)
    dep_classes.update(p.get("depreciation", {}).get("classes", {}))
    capex_tbl = []
    for i, amt in rows:
        imp = _num(i.get("imported_share") or 0, f"Imported share ({i.get('label')})", 0, 1)
        d_amt = 0.0 if duty_exempt_capex else amt * imp * duty
        v_amt = amt * vat * vat_nr if i.get("vatable") is not False else 0.0
        cls = i.get("dep_class") or "equipment"
        if cls not in dep_classes:
            raise InputError(f"Unknown depreciation class {cls!r} for {i.get('label')}")
        capex_tbl.append({"id": i.get("id"), "Item": i.get("label"), "Group": i.get("group", "Other"),
                          "Base amount": amt, "Customs duty": d_amt, "Non-recoverable VAT": v_amt,
                          "Total": amt + d_amt + v_amt, "Depreciation class": cls,
                          "Status": i.get("status", "user"), "Source": i.get("source", "")})
    capex_df = pd.DataFrame(capex_tbl)
    fci_base = float(capex_df["Total"].sum()) if len(capex_df) else 0.0
    if fci_base <= 0:
        warn.append("Fixed capital investment is zero: check CAPEX inputs.")

    phasing = [float(x) for x in (tim.get("capex_phasing") or [1.0 / C] * C)]
    if len(phasing) != C:
        raise InputError(f"CAPEX phasing needs {C} values (one per construction year); got {len(phasing)}")
    s = sum(phasing)
    if s <= 0:
        raise InputError("CAPEX phasing must sum to a positive number")
    if abs(s - 1) > 1e-6:
        warn.append(f"CAPEX phasing summed to {s:.3f}; it was normalised to 100 %.")
        phasing = [x / s for x in phasing]

    capex = np.zeros(K)
    class_basis = {}
    for c in range(C):
        f = phasing[c] * e("capex", c)
        capex[c] += fci_base * f
    for _, r in capex_df.iterrows():
        nominal = sum(r["Total"] * phasing[c] * e("capex", c) for c in range(C))
        class_basis[r["Depreciation class"]] = class_basis.get(r["Depreciation class"], 0.0) + nominal

    # land
    land = p.get("land") or {}
    land_mode = land.get("mode", "lease")
    land_cap = np.zeros(K); land_rec = np.zeros(K); land_lease_base = 0.0
    if land_mode == "purchase":
        lc = _num(land.get("purchase_cost", 0), "Land purchase cost", 0)
        land_cap[0] = lc
        land_rec[T] = lc * _num(land.get("recovery_share", 1.0), "Land value recovered at end", 0, 5)
    else:
        area = _num(land.get("area_m2", 0) or 0, "Land area (m²)", 0)
        rate = _num(land.get("lease_rate", 0) or 0, "Land lease rate", 0)
        land_lease_base = area * rate
    land_gain = land_rec[T] - land_cap[0]

    # start-up
    su = p.get("startup") or {}
    su_amt = _num(su.get("amount", 0) or 0, "Start-up cost", 0)
    su_k = C - 1
    startup = np.zeros(K); startup[su_k] = su_amt * e("capex", su_k)
    su_capitalised = su.get("tax_treatment", "expense") == "capitalise"
    if su_capitalised:
        class_basis["equipment"] = class_basis.get("equipment", 0.0) + startup[su_k]

    # ---------------- OPEX -------------------------------------------------
    var_items = p.get("variable_costs") or []
    var_by_cat = {}
    var_total = np.zeros(K)
    var_tbl = []
    v_per_sold_unit = 0.0  # base-year, steady state, per unit sold
    for v in var_items:
        cons = _num(v.get("specific_consumption"), f"Specific consumption ({v.get('label')})", 0)
        price = _num(v.get("unit_price"), f"Unit price ({v.get('label')})", 0)
        imp = _num(v.get("imported_share") or 0, f"Imported share ({v.get('label')})", 0, 1)
        unit_cost = price * (1 + (0 if duty_exempt_inputs else imp * duty) +
                             (vat * vat_nr if v.get("vatable") is not False else 0))
        basis = v.get("basis") or "gross"
        qty = gross if basis == "gross" else sales
        key = v.get("esc") or "raw_materials"
        arr = np.array([qty[k] * cons * unit_cost * e(key, k) for k in ks])
        var_total += arr
        cat = v.get("category", "Raw materials")
        var_by_cat[cat] = var_by_cat.get(cat, np.zeros(K)) + arr
        per_sold = cons * unit_cost * ((1 / (yld * (1 - loss) * sell)) if basis == "gross" else 1)
        v_per_sold_unit += per_sold
        var_tbl.append({"Item": v.get("label"), "Category": cat, "Consumption per unit": cons,
                        "Consumption unit": v.get("consumption_unit", ""), "Unit price (incl. duty/VAT)": unit_cost,
                        "Basis": basis, "Steady-state annual cost (base-year money)": per_sold * sales_full,
                        "Status": v.get("status", "user"), "Source": v.get("source", "")})

    fix_items = p.get("fixed_costs") or []
    fix_by_cat = {}
    fix_total = np.zeros(K)
    fix_tbl = []
    fixed_base_total = 0.0
    for f in fix_items:
        b = f.get("basis") or "abs"
        if b == "abs":
            amt = _num(f.get("value"), f"Fixed cost ({f.get('label')})", 0)
        elif b == "pct_fci":
            amt = _num(f.get("value"), f"Fixed cost ({f.get('label')}) % of FCI", 0, 1) * fci_base
        elif b == "headcount":
            amt = _num(f.get("headcount"), f"Headcount ({f.get('label')})", 0) * \
                _num(f.get("salary"), f"Annual salary ({f.get('label')})", 0) * \
                (1 + _num(f.get("benefits_share") or 0, f"Benefits share ({f.get('label')})", 0, 3))
        else:
            raise InputError(f"Unknown fixed-cost basis {b!r}")
        if f.get("vatable") is True:
            amt *= (1 + vat * vat_nr)
        key = f.get("esc") or "other_opex"
        arr = np.array([amt * e(key, k) if C <= k <= T else 0.0 for k in ks])
        fix_total += arr
        cat = f.get("category", "Other fixed")
        fix_by_cat[cat] = fix_by_cat.get(cat, np.zeros(K)) + arr
        fixed_base_total += amt
        fix_tbl.append({"Item": f.get("label"), "Category": cat, "Annual amount (base-year money)": amt,
                        "Basis": b, "Status": f.get("status", "user"), "Source": f.get("source", "")})
    if land_lease_base > 0:
        arr = np.array([land_lease_base * e("other_opex", k) if C <= k <= T else 0.0 for k in ks])
        fix_total += arr
        fix_by_cat["Land lease"] = fix_by_cat.get("Land lease", np.zeros(K)) + arr
        fixed_base_total += land_lease_base
        fix_tbl.append({"Item": "Land lease", "Category": "Land lease",
                        "Annual amount (base-year money)": land_lease_base, "Basis": "area × rate",
                        "Status": land.get("status", "user"), "Source": land.get("source", "")})

    opex = var_total + fix_total

    # one-off deductible items
    eol = p.get("end_of_life") or {}
    decom = np.zeros(K)
    decom[T] = _num(eol.get("decommissioning_cost", 0) or 0, "Decommissioning cost", 0) * e("other_opex", T)
    ovh = p.get("overhaul") or {}
    overhaul = np.zeros(K)
    oamt = _num(ovh.get("amount", 0) or 0, "Overhaul/replacement amount", 0)
    oint = int(_num(ovh.get("interval_years", 0) or 0, "Overhaul interval", 0))
    if oamt > 0 and oint > 0:
        for j in range(oint, N, oint):          # not in the final year
            overhaul[op_k[j]] = oamt * e("other_opex", op_k[j])

    # working capital
    wc = p.get("working_capital") or {}
    wm = wc.get("method", "abs")
    steady_rev_base = sales_full * (p_main + byprod_rev_per_unit) + other_inc_base
    steady_opex_base = v_per_sold_unit * sales_full + fixed_base_total
    if wm == "abs":
        wc_amt = _num(wc.get("value", 0) or 0, "Working capital", 0)
    elif wm == "pct_revenue":
        wc_amt = _num(wc.get("value"), "Working capital (% of annual revenue)", 0, 2) * steady_rev_base
    elif wm == "months_opex":
        wc_amt = _num(wc.get("value"), "Working capital (months of cash OPEX)", 0, 24) / 12 * steady_opex_base
    else:
        raise InputError(f"Unknown working-capital method {wm!r}")
    wc_inv = np.zeros(K); wc_rec = np.zeros(K)
    wc_inv[C - 1] = wc_amt
    wc_rec[T] = wc_amt * _num(wc.get("recovery_share", 1.0), "Working capital recovered", 0, 1)

    # ---------------- depreciation & disposal -----------------------------
    dep = np.zeros(K)
    salvage = np.zeros(K)
    gain = np.zeros(K)
    dep_tbl = []
    salv_share = p.get("end_of_life", {}).get("salvage_share", {}) or {}
    for cls, basis in class_basis.items():
        cfg = dep_classes[cls]
        meth = cfg.get("method", "none")
        if meth == "none":
            continue
        mv_share = float(salv_share.get(cls, 0) or 0)
        d, bv_end = dep_schedule(basis, N, meth, rate=cfg.get("rate"), life=cfg.get("life"),
                                 salvage_for_sl=basis * float(cfg.get("sl_salvage_share", 0) or 0),
                                 macrs_class=cfg.get("macrs_class", 5))
        for j in range(1, N + 1):
            dep[op_k[j]] += d[j - 1]
        mv = basis * mv_share
        salvage[T] += mv
        gain[T] += mv - bv_end
        dep_tbl.append({"Class": cls, "Method": meth, "Rate": cfg.get("rate"),
                        "MACRS class": cfg.get("macrs_class") if meth == "macrs" else None,
                        "Depreciable basis": basis, "Total depreciation": sum(d),
                        "Book value at end": bv_end, "Market (salvage) value": mv})
    gain[T] += land_gain
    one_off = overhaul + decom + (0 if su_capitalised else startup)

    # ---------------- income tax ------------------------------------------
    hol_years = int(_num(tax.get("holiday_years", 0) or 0, "Tax holiday years", 0, 50))
    hol_ok = bool(tax.get("holiday_eligibility_documented", False))
    pillar2 = bool(tax.get("pillar2_in_scope", False))
    min_rate = 0.15 if pillar2 else 0.0
    rate_k = np.full(K, t_rate)
    in_hol = np.zeros(K, dtype=bool)
    if hol_years > 0 and hol_ok:
        for j in range(1, min(hol_years, N) + 1):
            rate_k[op_k[j]] = min(t_rate, min_rate)
            in_hol[op_k[j]] = True
    elif hol_years > 0 and not hol_ok:
        warn.append("A tax holiday was entered but eligibility is not marked as documented, so it was NOT applied.")
    loss_mode = tax.get("loss_mode", "carryforward")
    cf_years = int(_num(tax.get("loss_carryforward_years", 5), "Loss carry-forward years", 0, 100))

    def income_tax(taxable):
        out = np.zeros(K)
        if loss_mode == "immediate":
            return rate_k * taxable
        pool = []   # [amount, expiry_k or None]
        for k in range(T + 1):
            ti = taxable[k]
            pool = [x for x in pool if x[1] is None or x[1] >= k]
            if ti < 0:
                indefinite = in_hol[k] and tax.get("holiday_losses_indefinite", True)
                pool.append([-ti, None if indefinite else k + cf_years])
                continue
            if in_hol[k] and min_rate == 0:
                continue  # exempt income does not absorb losses
            for x in pool:
                use = min(x[0], ti)
                x[0] -= use; ti -= use
                if ti <= 0:
                    break
            pool = [x for x in pool if x[0] > 1e-9]
            out[k] = rate_k[k] * ti
        return out

    taxable_u = revenue - opex - one_off - dep + gain
    taxable_u[T + 1:] = 0
    tax_u_acc = income_tax(taxable_u)

    # ---------------- financing -------------------------------------------
    ds = _num(fin.get("debt_share", 0) or 0, "Debt share", 0, 1)
    ir = _num(fin.get("interest_rate", 0) or 0, "Loan interest rate", 0, 1)
    tenor = int(_num(fin.get("tenor_years", 0) or 0, "Loan repayment period (years)", 0, 40))
    grace = int(_num(fin.get("grace_years", 0) or 0, "Grace period (years)", 0, 20))
    fee_pct = _num(fin.get("upfront_fee", 0) or 0, "Up-front fee", 0, 0.2)
    funding_need = capex + land_cap + startup + wc_inv
    draws = ds * funding_need
    interest = np.zeros(K); principal = np.zeros(K); fee = np.zeros(K)
    if ds > 0:
        if tenor <= 0:
            raise InputError("Debt share > 0 needs a repayment period of at least 1 year")
        first = int(np.argmax(draws > 0))
        fee[first] = fee_pct * draws.sum()
        bal = 0.0
        rep_start = C + grace          # first repayment at operating year (1 + grace)
        annuity = None
        ep = None
        for k in range(K):
            interest[k] = bal * ir
            if rep_start <= k < rep_start + tenor and bal > 0:
                if fin.get("repayment", "annuity") == "annuity":
                    if annuity is None:
                        annuity = bal * crf(ir, tenor)
                    principal[k] = min(annuity - interest[k], bal)
                else:
                    if ep is None:
                        ep = bal / tenor
                    principal[k] = min(ep, bal)
                bal -= principal[k]
            bal += draws[k]
        if bal > 1e-6:
            principal[T] += bal
            warn.append("Loan not fully repaid within the project life; remaining balance repaid in the final year.")
    taxable_l = taxable_u - interest - fee
    taxable_l[T + 1:] = 0
    tax_l_acc = income_tax(taxable_l)

    def shift(x):
        if lag == 0:
            return x
        y = np.zeros(K); y[1:] = x[:-1]
        return y
    tax_u = shift(tax_u_acc); tax_l = shift(tax_l_acc)

    # ---------------- cash flows ------------------------------------------
    fcf = (revenue - opex - one_off - tax_u - capex - land_cap - wc_inv + salvage + land_rec + wc_rec)
    fcfe = (revenue - opex - one_off - tax_l - capex - land_cap - wc_inv + salvage + land_rec + wc_rec
            + draws - interest - principal - fee)
    net_profit = revenue - opex - one_off - dep + gain - interest - fee - tax_l_acc

    i_d = _num(p["discount"].get("rate"), "Discount rate (MARR)", -0.5, 1)
    i_e = _num(fin.get("cost_of_equity", i_d) or i_d, "Cost of equity", -0.5, 1)
    df = (1 + i_d) ** -ks.astype(float)
    start_year = int(tim.get("start_year") or 0)
    phase = []
    for k in ks:
        if k < C - 1:
            phase.append("Construction")
        elif k == C - 1:
            phase.append("Construction / start-up")
        elif k <= T:
            phase.append("Operation" + (" + closure" if k == T else ""))
        else:
            phase.append("Tax settlement")
    cf = pd.DataFrame({
        "k (end of year)": ks,
        "Calendar year": [start_year + int(k) if start_year else None for k in ks],
        "Phase": phase,
        "Operating year": [j_of_k.get(k, None) for k in ks],
        "Gross production": gross, "Sales volume": sales,
        "Revenue: main product": rev_main, "Revenue: by-products": rev_by, "Other income": other_inc,
        "Total revenue": revenue,
        "Variable OPEX": var_total, "Fixed OPEX": fix_total, "Total cash OPEX": opex,
        "Start-up / overhaul / decommissioning": one_off,
        "Depreciation": dep, "Gain (loss) on disposal": gain,
        "Taxable income (project)": taxable_u, "Income tax (project)": tax_u,
        "Fixed capital": capex, "Land purchase": land_cap, "Working capital": wc_inv,
        "Salvage value": salvage, "Land recovery": land_rec, "Working capital recovery": wc_rec,
        "Project net cash flow": fcf,
        "Cumulative project cash flow": np.cumsum(fcf),
        "Discount factor": df,
        "Discounted project cash flow": fcf * df,
        "Cumulative discounted cash flow": np.cumsum(fcf * df),
        "Loan draw": draws, "Interest": interest, "Principal repayment": principal, "Loan fee": fee,
        "Income tax (levered)": tax_l, "Net profit (after tax)": net_profit,
        "Equity net cash flow": fcfe,
    })

    # ---------------- KPIs -------------------------------------------------
    tci_nominal = float(capex.sum() + land_cap.sum() + startup.sum() + wc_amt)
    tci_base = fci_base + (land_cap[0]) + su_amt + wc_amt
    steady_j = next((j for j in range(1, N + 1) if ramp_j(j) >= 1.0), N)
    sk = op_k[steady_j]
    var_ss = v_per_sold_unit * sales_full
    fixed_ss = fixed_base_total
    rev_ss = steady_rev_base
    cash_cost_unit = (var_ss + fixed_ss) / sales_full if sales_full > 0 else None
    full_cost_unit = (var_ss + fixed_ss + dep[sk]) / sales_full if sales_full > 0 else None
    contrib = p_main + byprod_rev_per_unit - v_per_sold_unit
    be_cash = fixed_ss / contrib if contrib > 0 else None
    be_acc = (fixed_ss + dep[sk]) / contrib if contrib > 0 else None
    op_years_np = [net_profit[op_k[j]] for j in range(1, N + 1)]
    avg_np = float(np.mean(op_years_np))
    kpi = {
        "currency": p["meta"].get("currency", "OMR"),
        "product_unit": p["meta"].get("product_unit", "unit"),
        "FCI (base-year money)": fci_base,
        "TCI (base-year money)": tci_base,
        "TCI (as spent, escalated)": tci_nominal,
        "Working capital": wc_amt,
        "Start-up cost": su_amt,
        "Steady-state operating year": steady_j,
        "Annual revenue (steady state, base-year money)": rev_ss,
        "Annual variable OPEX (steady state)": var_ss,
        "Annual fixed OPEX (steady state)": fixed_ss,
        "Annual depreciation (steady-state year)": float(dep[sk]),
        "Annual net profit (steady-state year, as spent)": float(net_profit[sk]),
        "Average annual net profit": avg_np,
        "Annual sales volume (steady state)": sales_full,
        "Unit cash production cost": cash_cost_unit,
        "Unit production cost incl. depreciation": full_cost_unit,
        "Variable cost per unit sold": v_per_sold_unit,
        "By-product revenue per unit sold": byprod_rev_per_unit,
        "Break-even sales volume (cash)": be_cash,
        "Break-even sales volume (incl. depreciation)": be_acc,
        "Break-even as % of capacity (cash)": (be_cash / sales_at_100) if be_cash is not None else None,
        "Break-even as % of capacity (incl. depreciation)": (be_acc / sales_at_100) if be_acc is not None else None,
        "Sales volume at 100 % utilisation": sales_at_100,
        "Discount rate": i_d,
        "NPV (project, after tax)": npv(i_d, fcf),
        "IRR (project, after tax)": irr(fcf),
        "Equity NPV": npv(i_e, fcfe) if ds > 0 else None,
        "Equity IRR": irr(fcfe) if ds > 0 else None,
        "ROI (average annual net profit / TCI)": avg_np / tci_nominal if tci_nominal else None,
        "Simple payback (years from k=0)": payback(fcf),
        "Discounted payback (years from k=0)": payback(fcf, i_d),
        "First operating year index k": C,
        "Before-tax project NPV": npv(i_d, fcf + tax_u),
        "Before-tax project IRR": irr(fcf + tax_u),
        "Selling price (main product)": p_main,
    }
    for name in ("Simple payback (years from k=0)", "Discounted payback (years from k=0)"):
        v = kpi[name]
        kpi[name.replace("k=0", "start of operation")] = (v - (C - 1)) if v is not None else None
    trace = {"capex": capex_df, "variable": pd.DataFrame(var_tbl), "fixed": pd.DataFrame(fix_tbl),
             "depreciation": pd.DataFrame(dep_tbl), "var_by_cat": var_by_cat, "fix_by_cat": fix_by_cat,
             "C": C, "N": N, "T": T}
    opts = p.get("options") or {}
    kpi["Taxes included"] = bool(opts.get("include_tax", True))
    kpi["Loan financing included"] = bool(opts.get("include_financing", True))
    res = Result(cf=cf, kpi=kpi, trace=trace, warnings=warn)
    if compute_msp:
        res.kpi["Minimum selling price (NPV = 0)"] = msp(p)
    return res


def msp(p: dict, lo: float = 0.0):
    """Main-product price (base-year money) at which project NPV = 0."""
    def f(price):
        q = copy.deepcopy(p)
        for x in q["products"]:
            if x.get("is_main"):
                x["price"] = price
        return run(q, compute_msp=False).kpi["NPV (project, after tax)"]
    base = next(x["price"] for x in p["products"] if x.get("is_main"))
    if f(lo) >= 0:
        return lo
    hi = max(base, 1e-6)
    for _ in range(60):
        if f(hi) > 0:
            break
        hi *= 2
    else:
        return None
    a, b = lo, hi
    for _ in range(100):
        m = 0.5 * (a + b)
        if f(m) > 0:
            b = m
        else:
            a = m
        if b - a < 1e-9 * max(1, b):
            break
    return 0.5 * (a + b)
