"""Project data model: parameter dictionary, provenance, locations, currency."""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CASES = ROOT / "cases"

OMR_TO_USD = 2.6008      # Central Bank of Oman fixed peg (source CBO_PEG)

STATUS_LABELS = {
    "verified": "Verified source data",
    "from_files": "Value from student's course files",
    "user": "User-defined assumption",
    "ai": "AI-generated estimate",
    "derived": "Derived / calculated from sourced values",
    "unverified": "Unverified - confirm before use",
}

# Scalar inputs: path, label, definition, unit ("{cur}" = project currency,
# "{u}" = product unit), tier (common / optional / industry-specific)
PARAMS = [
    ("meta.name", "Project name", "Name of the project being assessed", "-", "common"),
    ("meta.industry", "Industry", "Manufacturing sector", "-", "common"),
    ("meta.product", "Main product", "Principal saleable product", "-", "common"),
    ("meta.currency", "Currency", "Currency of all monetary inputs and results (OMR or USD)", "-", "common"),
    ("meta.product_unit", "Product unit", "Unit in which production and sales are measured", "-", "common"),
    ("technical.nameplate_capacity", "Nameplate capacity", "Design production rate at 100 % utilisation", "{u}/yr", "common"),
    ("technical.hourly_rate", "Hourly production rate", "Production per operating hour (hourly basis only)", "{u}/h", "optional"),
    ("technical.hours_per_day", "Operating hours per day", "Hours of operation per day (hourly basis only)", "h/day", "optional"),
    ("technical.days_per_year", "Operating days per year", "Days of operation per year (hourly basis only)", "day/yr", "optional"),
    ("technical.utilization", "Capacity utilisation", "Average share of nameplate capacity used in steady state", "fraction", "common"),
    ("technical.ramp_up", "Ramp-up profile", "Utilisation multiplier in the first operating years (e.g. 0.6, 0.85)", "fraction list", "optional"),
    ("technical.yield", "Process yield", "Share of gross output that is on-specification product", "fraction", "common"),
    ("technical.losses", "Post-production losses", "Share of good product lost in storage/handling/transport", "fraction", "optional"),
    ("technical.sell_through", "Sell-through", "Share of marketable output that is actually sold", "fraction", "optional"),
    ("timing.construction_years", "Construction period", "Years of capital spending; 1 = all capital at k = 0", "yr", "common"),
    ("timing.capex_phasing", "CAPEX phasing", "Share of fixed capital spent in each construction year", "fraction list", "common"),
    ("timing.start_year", "Calendar year at k = 0", "Calendar year corresponding to the end of the first construction year", "year", "optional"),
    ("timing.operating_years", "Operating life", "Number of operating years analysed", "yr", "common"),
    ("land.mode", "Land tenure", "Lease (annual rent) or purchase (capital, recovered at the end)", "-", "common"),
    ("land.area_m2", "Land area", "Plot area", "m²", "common"),
    ("land.lease_rate", "Land lease rate", "Annual rent per square metre", "{cur}/m²/yr", "common"),
    ("land.purchase_cost", "Land purchase cost", "Land cost if purchased (not depreciable)", "{cur}", "optional"),
    ("working_capital.method", "Working-capital basis", "abs = amount; pct_revenue = share of annual revenue; months_opex = months of cash OPEX", "-", "common"),
    ("working_capital.value", "Working-capital value", "Amount, share or months according to the basis", "varies", "common"),
    ("startup.amount", "Start-up cost", "One-off commissioning/start-up expense at k = C-1", "{cur}", "optional"),
    ("startup.tax_treatment", "Start-up tax treatment", "expense (deducted when incurred) or capitalise (depreciated with equipment)", "-", "optional"),
    ("end_of_life.decommissioning_cost", "Decommissioning cost", "Closure cost in the final year (tax-deductible)", "{cur}", "optional"),
    ("overhaul.amount", "Major overhaul / replacement", "Periodic expensed overhaul cost", "{cur}", "optional"),
    ("overhaul.interval_years", "Overhaul interval", "Years between overhauls", "yr", "optional"),
    ("other_income", "Other project income", "Other annual income (e.g. services), escalated with product price", "{cur}/yr", "optional"),
    ("escalation.product_price", "Product price escalation", "Annual change in selling prices", "fraction/yr", "common"),
    ("escalation.raw_materials", "Raw-material cost escalation", "Annual change in raw-material prices", "fraction/yr", "common"),
    ("escalation.utilities", "Utility cost escalation", "Annual change in utility tariffs", "fraction/yr", "common"),
    ("escalation.labour", "Labour cost escalation", "Annual change in wages", "fraction/yr", "common"),
    ("escalation.other_opex", "Other OPEX escalation", "Annual change in other operating costs", "fraction/yr", "common"),
    ("escalation.capex", "CAPEX escalation during construction", "Annual change in capital costs", "fraction/yr", "optional"),
    ("tax.cit_rate", "Corporate income tax rate", "Statutory rate on taxable income", "fraction", "common"),
    ("tax.loss_mode", "Tax-loss treatment", "carryforward (stand-alone project) or immediate (losses offset other company income)", "-", "common"),
    ("tax.loss_carryforward_years", "Loss carry-forward period", "Years a tax loss can be used", "yr", "common"),
    ("tax.holiday_years", "Tax exemption period", "Years of income-tax exemption from start of operations", "yr", "optional"),
    ("tax.holiday_eligibility_documented", "Exemption eligibility documented", "Tick only when eligibility is documented; otherwise the exemption is not applied", "yes/no", "optional"),
    ("tax.pillar2_in_scope", "Pillar Two group (>= EUR 750 m revenue)", "If yes, a 15 % minimum tax replaces a 0 % holiday", "yes/no", "optional"),
    ("tax.payment_lag_years", "Tax payment lag", "0 = tax paid in the year earned (textbook); 1 = paid the following year", "yr", "optional"),
    ("tax.vat_rate", "VAT rate", "Value-added tax rate on purchases", "fraction", "common"),
    ("tax.vat_nonrecoverable_share", "Non-recoverable share of input VAT", "Share of input VAT that cannot be reclaimed (0 if fully VAT-registered)", "fraction", "common"),
    ("tax.vat_zero_rated_inputs", "Inputs zero-rated (zone)", "Supplies into an SEZ/free zone zero-rated (only if documented)", "yes/no", "optional"),
    ("tax.customs_rate", "Customs duty rate", "Duty on CIF value of non-GCC imports", "fraction", "common"),
    ("tax.customs_exempt_capex", "Customs exemption on equipment", "Approved exemption on capital goods imports", "yes/no", "optional"),
    ("tax.customs_exempt_inputs", "Customs exemption on production inputs", "Approved exemption on imported raw materials", "yes/no", "optional"),
    ("financing.debt_share", "Debt share", "Share of each year's funding need financed by debt", "fraction", "common"),
    ("financing.interest_rate", "Loan interest rate", "Annual interest on outstanding balance", "fraction/yr", "common"),
    ("financing.tenor_years", "Repayment period", "Number of annual repayments", "yr", "common"),
    ("financing.grace_years", "Grace period", "Operating years before the first repayment", "yr", "optional"),
    ("financing.repayment", "Repayment method", "annuity (level payments) or equal_principal", "-", "optional"),
    ("financing.upfront_fee", "Up-front loan fee", "Fee as a share of total loan, paid at first draw", "fraction", "optional"),
    ("financing.cost_of_equity", "Cost of equity", "Discount rate for equity cash flows", "fraction/yr", "optional"),
    ("discount.rate", "Discount rate (hurdle rate, MARR) - project assumption", "After-tax minimum attractive rate of return applied to project cash flows. A project assumption chosen by the user, not an official Oman rate. Base case 10 % nominal; see the hurdle-rate table in Results", "fraction/yr", "common"),
    ("discount.basis", "Discount-rate basis", "Explanation of how the discount rate was chosen", "-", "common"),
]


def get_path(d, path, default=None):
    cur = d
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def set_path(d, path, value):
    parts = path.split(".")
    cur = d
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value


def load_sources():
    return json.loads((DATA / "sources.json").read_text())


def load_locations():
    return json.loads((DATA / "locations.json").read_text())["locations"]


def list_cases():
    return sorted(CASES.glob("*.json"))


def load_case(path):
    return json.loads(Path(path).read_text())


def fx_from_omr(currency):
    return 1.0 if currency == "OMR" else OMR_TO_USD if currency == "USD" else None


def apply_location(p: dict, loc_id: str, incentives_documented: bool = False):
    """Return (new_project, change_log). Location values replace the
    project's land-lease rate, electricity/water/gas prices and incentive
    settings where a verified value exists. Incentives are only switched on
    when `incentives_documented` is True."""
    locs = load_locations()
    loc = locs[loc_id]
    q = copy.deepcopy(p)
    q["meta"]["location"] = loc_id
    fx = fx_from_omr(q["meta"].get("currency", "OMR"))
    log = []

    def val(key):
        return (loc.get(key) or {}).get("value")

    def src(key):
        return (loc.get(key) or {}).get("source")

    lr = val("land_lease_omr_m2_yr")
    if q.get("land", {}).get("mode", "lease") == "lease":
        if lr is not None:
            q["land"]["lease_rate"] = lr * fx
            q["land"]["status"], q["land"]["source"] = "verified", src("land_lease_omr_m2_yr")
            q.setdefault("provenance", {})["land.lease_rate"] = {
                "status": "verified", "source": src("land_lease_omr_m2_yr"),
                "note": f"{loc.get('name', loc_id)} published rate"}
            log.append(("Land lease rate", lr * fx, src("land_lease_omr_m2_yr")))
        else:
            log.append(("Land lease rate", "no verified value - project input kept", None))
    for key, cat, unit in (("electricity_omr_kwh", "Electricity", "kWh"),
                           ("water_omr_m3", "Water", "m3"),
                           ("gas_omr_mmbtu", "Natural gas", "MMBtu")):
        v = val(key)
        for item in q.get("variable_costs", []):
            if item.get("category") == cat:
                if v is not None:
                    item["unit_price"] = v * fx
                    item["status"], item["source"] = "verified", src(key)
                    log.append((f"{cat} price per {unit}", v * fx, src(key)))
                else:
                    log.append((f"{cat} price", "no verified value - project input kept", None))
    if not (q.get("options") or {}).get("include_tax", True):
        log.append(("Tax exemption / customs / VAT incentives", "not applied: taxes and customs are switched off", None))
        return q, log
    hol = val("tax_holiday_years") or 0
    q["tax"]["holiday_years"] = hol
    q["tax"]["holiday_eligibility_documented"] = bool(incentives_documented and hol > 0)
    for key in ("customs_exempt_capex", "customs_exempt_inputs", "vat_zero_rated_inputs"):
        q["tax"][key] = bool(incentives_documented and val(key))
    log.append(("Tax exemption years available", hol, src("tax_holiday_years")))
    log.append(("Incentives applied", "yes" if incentives_documented else "no (eligibility not documented)", None))
    return q, log


def mark_user_edit(p: dict, path: str, old):
    """Record that the user changed an input, keeping the earlier value and its
    source so the report can show the reference beside the value used."""
    prov = p.setdefault("provenance", {})
    pr = prov.get(path) or {}
    if pr.get("status") == "user" and "previous" in pr:
        return            # keep the first reference value
    prov[path] = {"status": "user", "source": None,
                  "note": f"Edited by user (previous {STATUS_LABELS.get(pr.get('status', 'user'))} value: {old})"
                  if pr else "Entered by user",
                  "previous": old, "previous_status": pr.get("status"), "previous_source": pr.get("source"),
                  "previous_note": pr.get("note")}


def reference_note(p: dict, path: str, pct: bool = True) -> str:
    """'' or e.g. 'changed by user; reference value 15 % (PwC ...)'."""
    pr = (p.get("provenance") or {}).get(path) or {}
    prev = pr.get("previous")
    if pr.get("status") != "user" or prev is None or prev == get_path(p, path):
        return ""
    val = f"{prev*100:g} %" if (pct and isinstance(prev, (int, float))) else str(prev)
    src = load_sources().get(pr.get("previous_source") or "", {}).get("name")
    if src:
        src = src.split(" (")[0]
        src = src if len(src) <= 80 else src[:78] + "…"
    lab = STATUS_LABELS.get(pr.get("previous_status"), "")
    return f"changed by user; reference value {val}" + (f", {lab.lower()}: {src}" if src else f", {lab.lower()}" if lab else "")
