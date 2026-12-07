"""Equipment-based CAPEX estimator (Turton correlations, CEPCI-adjusted).

A second, independent route to a capital cost, to put beside the CAPEX the user
typed in. The user lists the main process equipment with a size; this module
returns the purchased cost and an installed (direct) cost.

What is calculated
------------------
1. Purchased cost of each item from a published size-cost correlation,
   C_p = f(S), with a material factor and the number of units. The correlation
   set is the one bundled with OpenPyTEA; most of the entries used here are the
   Turton et al. (2018) Appendix A correlations, which carry a 2001 cost basis.
   Every row reports which source its correlation came from.
2. Escalation from the correlation's own cost year to a target year with the
   Chemical Engineering Plant Cost Index:

       C_target = C_base x CEPCI_target / CEPCI_base

3. An installed ("direct") cost, purchased cost multiplied by the sum of the
   erection, piping, instrumentation, electrical, civil, structural and lagging
   factors for the process type (Solids, Fluids, Mixed, Electrical). For a
   fluid-processing plant this multiplier is 3.2.

Two conventions of the underlying package are worth knowing, because they are
visible in the output:

* The **material factor is applied to the installed cost, not the purchased
  cost** (the Hand/Sinnott convention). Changing the material therefore leaves
  the purchased-cost column unchanged and moves the installed-cost column.
  Turton's own tables instead apply a material factor to the purchased cost, so
  the purchased-cost column here is the carbon-steel figure for the size given.
* A size **above** a correlation's published range is extrapolated silently; a
  size **below** it is refused outright. This module warns in both directions,
  and turns the refusal into a message naming the smallest size covered.

What this is NOT
----------------
This is a preliminary, order-of-magnitude estimate. Correlations are generic,
they are extrapolated when a size falls outside the published range, and no
site, licence, land or working-capital cost is included. Treat the result as a
study estimate (roughly -30 % to +50 %), never as a quotation. Nothing here
changes the project unless the user chooses to copy the rows across, and the
copied rows are labelled as derived values with their source.

Everything in this module is independent of tea/engine.py: it produces numbers
for the CAPEX table, it never takes part in the cash-flow calculation.
"""
from __future__ import annotations

import warnings

import pandas as pd

from .model import OMR_TO_USD, fx_from_omr

# Source ids registered in data/sources.json
SOURCE_CORRELATIONS = "TURTON2018"
SOURCE_PACKAGE = "OPENPYTEA"
SOURCE_CEPCI = "CEPCI"

PROCESS_TYPES = ("Fluids", "Solids", "Mixed", "Electrical")
DEFAULT_PROCESS_TYPE = "Fluids"

# Accuracy class of this kind of estimate (AACE Class 4 / study estimate)
ACCURACY_NOTE = "study-level estimate, about -30 % to +50 %"

ITEM_COLUMNS = ["label", "category", "type", "material", "size", "size2", "num_units"]


class EstimatorUnavailable(RuntimeError):
    """OpenPyTEA is not installed, so the estimator cannot run."""


# ---------------------------------------------------------------------------
# catalogue
# ---------------------------------------------------------------------------
def _openpytea():
    try:
        import openpytea
    except ImportError as exc:                                  # pragma: no cover
        raise EstimatorUnavailable(
            "The CAPEX estimator needs the OpenPyTEA package (pip install OpenPyTEA==3.2.3)."
        ) from exc
    return openpytea


def cepci_table() -> pd.DataFrame:
    """Annual CEPCI values available for escalation."""
    from openpytea.equipment import CEPCI_DF
    return CEPCI_DF[["cepci"]].copy()


def cepci_years() -> list[int]:
    return [int(y) for y in cepci_table().index]


def latest_cepci_year() -> int:
    return max(cepci_years())


def catalogue() -> pd.DataFrame:
    """Every size-cost correlation available, one row per equipment type."""
    op = _openpytea()
    out = []
    for cat in op.equipment_options():
        df = op.equipment_options(cat)
        for _, r in df.iterrows():
            out.append({
                "category": cat,
                "type": r["type"],
                "size unit": r.get("units"),
                "size min": r.get("s_lower"),
                "size max": r.get("s_upper"),
                "size 2 min": r.get("s2_lower"),
                "size 2 max": r.get("s2_upper"),
                "default material": r.get("default material"),
                "cost year": r.get("cost_year"),
                "source": r.get("source"),
                "key": r.get("key"),
            })
    cat_df = pd.DataFrame(out)
    cat_df["Turton"] = cat_df["key"].astype(str).str.contains("turton", case=False, na=False)
    return cat_df


def categories(turton_only: bool = False) -> list[str]:
    c = catalogue()
    if turton_only:
        c = c[c["Turton"]]
    return sorted(c["category"].unique())


def types_for(category: str, turton_only: bool = False) -> pd.DataFrame:
    """Correlations in one category, Turton entries first."""
    c = catalogue()
    c = c[c["category"] == category]
    if turton_only:
        c = c[c["Turton"]]
    return c.sort_values(["Turton", "type"], ascending=[False, True]).reset_index(drop=True)


def materials() -> list[str]:
    from openpytea.equipment import Equipment
    return list(Equipment.material_factors)


def installation_multiplier(process_type: str = DEFAULT_PROCESS_TYPE) -> float:
    """Installed (direct) cost / purchased cost for a process type."""
    from openpytea.equipment import Equipment
    f = Equipment.process_factors[process_type]
    return 1.0 + sum(f.values())


def _spec(category: str, eq_type: str) -> dict | None:
    c = catalogue()
    hit = c[(c["category"] == category) & (c["type"] == eq_type)]
    return None if hit.empty else hit.iloc[0].to_dict()


# ---------------------------------------------------------------------------
# estimate
# ---------------------------------------------------------------------------
def _range_note(spec: dict, size, which: str = "") -> str:
    lo = spec.get("size min" if not which else "size 2 min")
    hi = spec.get("size max" if not which else "size 2 max")
    unit = spec.get("size unit") or ""
    label = "Size" if not which else "Second size"
    try:
        lo, hi, size = float(lo), float(hi), float(size)
    except (TypeError, ValueError):
        return ""
    if size != size or lo != lo or hi != hi:
        return ""
    if size < lo:
        return (f"{label} {size:g} is below the published range {lo:g} to {hi:g} ({unit}); "
                "the correlation was extrapolated.")
    if size > hi:
        return (f"{label} {size:g} is above the published range {lo:g} to {hi:g} ({unit}); "
                "the correlation was extrapolated. Consider several parallel units.")
    return ""


def estimate(items, target_year: int | None = None, process_type: str = DEFAULT_PROCESS_TYPE,
             currency: str = "OMR") -> tuple[pd.DataFrame, list[str]]:
    """Cost every equipment item.

    Parameters
    ----------
    items : iterable of dict with keys label, category, type, material (optional),
            size, size2 (optional), num_units (optional)
    target_year : CEPCI year to escalate to; defaults to the latest available
    process_type : Fluids / Solids / Mixed / Electrical, sets the installation factor
    currency : "OMR" or "USD" - the correlations are in USD and are converted here

    Returns (DataFrame, notes). The DataFrame has one row per item; a row that
    could not be costed carries the reason in "Problem" and zero cost.
    """
    _openpytea()
    from openpytea.equipment import Equipment

    if process_type not in PROCESS_TYPES:
        raise ValueError(f"Unknown process type {process_type!r}; use one of {PROCESS_TYPES}")
    target_year = int(target_year or latest_cepci_year())
    years = cepci_years()
    if target_year not in years:
        raise ValueError(f"No CEPCI value for {target_year}; available {min(years)} to {max(years)}")

    fx = fx_from_omr(currency)
    if fx is None:
        raise ValueError(f"Unsupported currency {currency!r}")
    # correlations are in USD; OMR_TO_USD is USD per OMR
    to_project = fx / OMR_TO_USD
    mult = installation_multiplier(process_type)

    rows, notes = [], []
    for raw in items:
        label = (raw.get("label") or "").strip() or "(unnamed item)"
        cat, typ = raw.get("category"), raw.get("type")
        row = {"Item": label, "Category": cat, "Type": typ,
               "Material": raw.get("material"), "Size": raw.get("size"),
               "Size unit": "", "Units": int(raw.get("num_units") or 1),
               "Purchased cost": 0.0, "Installed cost": 0.0,
               "Correlation source": "", "Cost year": None, "Problem": ""}
        spec = _spec(cat, typ) if cat and typ else None
        if spec is None:
            row["Problem"] = "Unknown equipment category or type."
            rows.append(row)
            continue
        row["Size unit"] = spec.get("size unit") or ""
        row["Correlation source"] = spec.get("source") or ""
        row["Cost year"] = spec.get("cost year")
        size, size2 = raw.get("size"), raw.get("size2")
        if size is None or (isinstance(size, float) and size != size) or float(size) <= 0:
            row["Problem"] = f"Enter a size greater than zero ({row['Size unit']})."
            rows.append(row)
            continue

        needs_two = pd.notna(spec.get("size 2 min"))
        if needs_two and (size2 is None or (isinstance(size2, float) and size2 != size2)):
            row["Problem"] = "This correlation needs a second size value."
            rows.append(row)
            continue
        param = (float(size), float(size2)) if needs_two else float(size)

        material = raw.get("material") or spec.get("default material") or "Carbon steel"
        row["Material"] = material

        # warn about the size range before costing: a size above the published
        # range is extrapolated silently, one below it is refused outright
        for note in (_range_note(spec, size), _range_note(spec, size2, "2") if needs_two else ""):
            if note:
                notes.append(f"{label}: {note}")

        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                eq = Equipment(name=label, param=param, process_type=process_type,
                               category=cat, type=typ, material=material,
                               num_units=int(raw.get("num_units") or 1),
                               target_year=target_year)
            for w in caught:
                notes.append(f"{label}: {w.message}")
        except ValueError as exc:
            msg = str(exc)
            if "below lower bound" in msg:
                lo, unit = spec.get("size min"), spec.get("size unit") or ""
                row["Problem"] = (f"Size {float(size):g} is below the smallest size this correlation "
                                  f"covers ({float(lo):g} {unit}), which it will not extrapolate "
                                  "below. Enter a larger size or cost this item by hand.")
            else:
                row["Problem"] = msg
            rows.append(row)
            continue
        except Exception as exc:
            row["Problem"] = f"{type(exc).__name__}: {exc}"
            rows.append(row)
            continue

        row["Purchased cost"] = float(eq.purchased_cost) * to_project
        row["Installed cost"] = float(getattr(eq, "direct_cost", eq.purchased_cost * mult)) * to_project
        rows.append(row)

    df = pd.DataFrame(rows, columns=["Item", "Category", "Type", "Material", "Size", "Size unit",
                                     "Units", "Purchased cost", "Installed cost",
                                     "Correlation source", "Cost year", "Problem"])
    df.attrs["target_year"] = target_year
    df.attrs["process_type"] = process_type
    df.attrs["currency"] = currency
    df.attrs["installation_multiplier"] = mult
    return df, notes


def totals(df: pd.DataFrame) -> dict:
    ok = df[df["Problem"] == ""] if "Problem" in df else df
    return {"items": int(len(ok)),
            "failed": int(len(df) - len(ok)),
            "purchased": float(ok["Purchased cost"].sum()) if len(ok) else 0.0,
            "installed": float(ok["Installed cost"].sum()) if len(ok) else 0.0}


# ---------------------------------------------------------------------------
# comparison with the project's own CAPEX, and handover into it
# ---------------------------------------------------------------------------
def project_capex_total(p: dict) -> float:
    """Sum of the project's absolute CAPEX rows, in project currency.

    Percentage-based rows (fraction of equipment or of direct capital) are
    resolved the same way the engine does, so the comparison is like for like.
    """
    items = p.get("capex") or []
    # same two passes as engine.run(): equipment base, then direct, then % of direct
    eq_base = sum(float(i.get("value") or 0) for i in items
                  if (i.get("basis") or "abs") == "abs" and i.get("group") == "Equipment")
    amounts = []
    for i in items:
        b = i.get("basis") or "abs"
        if b == "abs":
            amounts.append(float(i.get("value") or 0))
        elif b == "pct_equipment":
            amounts.append(float(i.get("value") or 0) * eq_base)
        else:                                            # pct_direct, resolved below
            amounts.append(None)
    direct = sum(a for a in amounts if a is not None)
    return direct + sum(float(i.get("value") or 0) * direct
                        for i, a in zip(items, amounts) if a is None)


def comparison(p: dict, df: pd.DataFrame) -> pd.DataFrame:
    """Estimated installed cost against the CAPEX already in the project."""
    est_cur = df.attrs.get("currency")
    proj_cur = (p.get("meta") or {}).get("currency", "OMR")
    if est_cur and est_cur != proj_cur:
        raise ValueError(f"The estimate is in {est_cur} but the project is in {proj_cur}; "
                         "re-run the estimate in the project currency before comparing.")
    t = totals(df)
    typed = project_capex_total(p)
    rows = [("Equipment, purchased cost (estimator)", t["purchased"]),
            ("Equipment, installed cost (estimator)", t["installed"]),
            ("Fixed capital entered in the project", typed)]
    out = pd.DataFrame(rows, columns=["Basis", "Amount"])
    if typed > 0 and t["installed"] > 0:
        diff = (t["installed"] - typed) / typed * 100
        out.loc[len(out)] = ("Estimator installed vs project, difference", diff)
    return out


def to_capex_rows(df: pd.DataFrame, group: str = "Equipment", one_row: bool = True,
                  label: str | None = None) -> list[dict]:
    """Turn an estimate into rows for the project's CAPEX table.

    The rows are marked `derived` and carry the correlation source, so the input
    register and the report show where they came from. The engine is never
    called here; the user decides whether to add them.
    """
    ok = df[df["Problem"] == ""] if "Problem" in df else df
    if not len(ok):
        return []
    year = df.attrs.get("target_year", "")
    proc = df.attrs.get("process_type", DEFAULT_PROCESS_TYPE)
    note = (f"Estimated from published size-cost correlations, {proc} process, CEPCI {year} basis "
            f"({ACCURACY_NOTE}). Installed cost = purchased x {df.attrs.get('installation_multiplier', 0):.2f}.")
    if one_row:
        return [{"label": label or f"Equipment, installed (estimated, {len(ok)} items)",
                 "group": group, "basis": "abs",
                 "value": round(float(ok["Installed cost"].sum()), 2),
                 "dep_class": "equipment", "imported_share": 0.0, "vatable": False,
                 "status": "derived", "source": SOURCE_CORRELATIONS, "note": note}]
    rows = []
    for _, r in ok.iterrows():
        rows.append({"label": f"{r['Item']} (estimated)", "group": group, "basis": "abs",
                     "value": round(float(r["Installed cost"]), 2),
                     "dep_class": "equipment", "imported_share": 0.0, "vatable": False,
                     "status": "derived", "source": SOURCE_CORRELATIONS,
                     "note": f"{r['Category']} / {r['Type']}, {r['Size']} {r['Size unit']}, "
                             f"{r['Material']}. {r['Correlation source']}. {note}"})
    return rows
