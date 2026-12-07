"""Input tables and downloadable reports (PDF preliminary assessment, Excel)."""
from __future__ import annotations

import io
import json
from datetime import date

import pandas as pd

from .model import PARAMS, STATUS_LABELS, get_path, load_locations, load_sources

LIMITATIONS = [
    "Preliminary (order-of-magnitude) screening only; not a bankable feasibility study.",
    "Annual periods with end-of-year cash flows; intra-year timing, seasonal tariffs and monthly working-capital dynamics are not modelled.",
    "Working capital is a fixed amount invested before start-up and recovered in the final year (no escalation).",
    "Tax model: single corporate rate, optional exemption period, loss carry-forward with expiry; withholding taxes, Pillar Two detail, thin-capitalisation limits and Decision 180/2026 deductibility rules are not modelled.",
    "VAT is treated as a cost only for the non-recoverable share; VAT cash-timing effects are ignored.",
    "Incentives are applied only when the user marks eligibility as documented; eligibility is never inferred by the tool.",
    "Oman tariff, land and incentive values are as published on the access date and may be outdated (see each source's date).",
    "Location comparison changes only parameters with location data (land, electricity, water, gas, tax exemption, customs, VAT); logistics differences need user input.",
    "Sensitivity analysis (tornado, spider and Sobol) varies inputs over a symmetric user-chosen range with uniform probability; these ranges are assumptions, not fitted distributions, so the indices rank the inputs but are not probabilities of any outcome.",
    "The equipment CAPEX estimator is a study-level estimate (about -30 % to +50 %) from generic published size-cost correlations escalated by CEPCI; it covers process equipment only (no land, working capital, licences, site preparation or owner's costs), extrapolates outside the published size ranges, and is not a quotation. It affects results only where the user has copied its rows into the CAPEX table, where they appear as derived values.",
]


def _fmt(v):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:,.4g}" if abs(v) < 1000 else f"{v:,.0f}"
    if isinstance(v, list):
        return ", ".join(_fmt(x) for x in v)
    return "" if v is None else str(v)


def inputs_table(p, sources=None):
    sources = sources or load_sources()
    cur = p["meta"].get("currency", "OMR")
    u = p["meta"].get("product_unit", "unit")
    prov = p.get("provenance", {})
    opts = p.get("options") or {}
    rows = []

    def src_cols(sid):
        s = sources.get(sid) if sid else None
        if not s:
            return "", "", ""
        return s["name"], s.get("url", ""), s.get("accessed", "")

    for path, label, definition, unit, tier in PARAMS:
        v = get_path(p, path)
        if v is None and tier != "common":
            continue
        pr = prov.get(path, {})
        if not pr and path == "land.lease_rate" and p.get("land", {}).get("source"):
            pr = {"status": p["land"].get("status", "verified"), "source": p["land"]["source"]}
        status = pr.get("status", "user")
        name, url, acc = src_cols(pr.get("source"))
        shown = _fmt(v)
        sec0 = path.split(".")[0]
        if sec0 == "tax" and not opts.get("include_tax", True):
            shown = f"{shown} (not used: taxes and customs switched off)"
        if sec0 == "financing" and not opts.get("include_financing", True):
            shown = f"{shown} (not used: loan financing switched off)"
        rows.append({"Section": sec0, "Input": label, "Definition": definition,
                     "Unit": unit.replace("{cur}", cur).replace("{u}", u), "Value": shown,
                     "Tier": tier, "Status": STATUS_LABELS.get(status, status), "Source": name,
                     "Link": url, "Accessed": acc, "Conditions / notes": pr.get("note", "")})
    for sec, items, valkey, unitf in (
            ("products", p.get("products", []), "price", lambda i: f"{cur}/{u}"),
            ("capex", p.get("capex", []), "value",
             lambda i: {"abs": cur, "pct_equipment": "fraction of equipment", "pct_direct": "fraction of direct capital"}[(i.get("basis") or "abs")]),
            ("variable_costs", p.get("variable_costs", []), "unit_price",
             lambda i: f"{cur}/{i.get('consumption_unit', 'unit')}; {i.get('specific_consumption')} per {u} ({i.get('basis', 'gross')})"),
            ("fixed_costs", p.get("fixed_costs", []), "value",
             lambda i: {"abs": f"{cur}/yr", "pct_fci": "fraction of FCI per yr", "headcount": f"{i.get('headcount')} staff × {i.get('salary')} {cur}/yr"}[(i.get("basis") or "abs")])):
        for i in items:
            name, url, acc = src_cols(i.get("source"))
            rows.append({"Section": sec, "Input": i.get("label"), "Definition": i.get("category", i.get("group", "")),
                         "Unit": unitf(i), "Value": _fmt(i.get(valkey)) if i.get("basis") != "headcount" else _fmt(i.get("salary")),
                         "Tier": "common" if sec in ("products", "capex") else "industry-specific",
                         "Status": STATUS_LABELS.get(i.get("status", "user"), i.get("status")),
                         "Source": name, "Link": url, "Accessed": acc, "Conditions / notes": i.get("note", "")})
    return pd.DataFrame(rows)


def sobol_sheet(sob):
    """Sobol indices as one table for the Excel sheet and the PDF, with the
    settings that produced them appended so the result can be reproduced."""
    if not sob or sob.get("indices") is None:
        return pd.DataFrame()
    d = sob["indices"].sort_values("ST", ascending=False)
    m = sob["meta"]
    rows = [{"Input": r["Parameter"],
             "First order S1": round(float(r["S1"]), 4),
             "S1 confidence +/-": round(float(r["S1 conf"]), 4),
             "Total order ST": round(float(r["ST"]), 4),
             "ST confidence +/-": round(float(r["ST conf"]), 4),
             "Interaction (ST - S1)": round(float(r["Interaction (ST - S1)"]), 4)}
            for _, r in d.iterrows()]
    note = (f"Metric {m['metric']}; all inputs varied together over +/-{m['range']*100:g} %; "
            f"Saltelli sampling n = {m['n']}, {m['runs']} model runs, seed {m['seed']}; "
            f"S1 sums to {m.get('sum_S1', float('nan')):.3f}"
            + (f"; {m['failed']} failed runs filled with the median" if m.get("failed") else "")
            + ". Confidence intervals are SALib bootstrap values. Method: Saltelli et al. (2010), "
              "SALib (Herman and Usher, 2017).")
    rows.append({"Input": "Method and settings", "First order S1": None, "S1 confidence +/-": None,
                 "Total order ST": None, "ST confidence +/-": None, "Interaction (ST - S1)": note})
    return pd.DataFrame(rows)


def num(x):
    """Readable number: 4 significant figures for small values, thousands separators for large."""
    if x is None:
        return "n/a"
    a = abs(x)
    return f"{x:,.0f}" if a >= 1000 else f"{x:,.2f}" if a >= 10 else f"{x:.4g}"


def kpi_table(res, p=None):
    k = res.kpi
    tax_on = ((p or {}).get("options") or {}).get("include_tax", True)
    at = "after-tax" if tax_on else "before-tax (taxes switched off)"
    cur, u = k["currency"], k["product_unit"]
    def money(x): return "n/a" if x is None else f"{x:,.0f} {cur}"
    def pct(x): return "Not defined: the cash flows do not change sign" if x is None else f"{x*100:.2f} %"
    def yrs(x): return "Investment not recovered during the project life" if x is None else f"{x:.2f} yr"
    def unit(x): return "No price within the search range gives NPV = 0" if x is None else f"{num(x)} {cur}/{u}"
    def qty(x): return "Not reached: price does not exceed variable cost" if x is None else f"{x:,.0f} {u}/yr"
    rows = [
        ("Total capital investment (TCI, as spent)", money(k["TCI (as spent, escalated)"]), "FCI + land purchase + start-up + working capital"),
        ("Fixed capital investment (base-year money)", money(k["FCI (base-year money)"]), "Sum of CAPEX items incl. customs and non-recoverable VAT"),
        ("Working capital", money(k["Working capital"]), "Invested at k = C-1, recovered at k = T"),
        ("Annual revenue (steady state)", money(k["Annual revenue (steady state, base-year money)"]), "Base-year prices"),
        ("Annual variable operating cost", money(k["Annual variable OPEX (steady state)"]), "Base-year money"),
        ("Annual fixed operating cost", money(k["Annual fixed OPEX (steady state)"]), "Base-year money, incl. land lease"),
        ("Annual net profit (steady-state year)", money(k["Annual net profit (steady-state year, as spent)"]), "After interest and tax" if tax_on else "No income tax (switched off)"),
        ("Unit cash production cost", unit(k["Unit cash production cost"]), "(variable + fixed OPEX) / units sold"),
        ("Unit production cost incl. depreciation", unit(k["Unit production cost incl. depreciation"]), "Adds steady-state depreciation"),
        ("Minimum selling price (MSP)", unit(k.get("Minimum selling price (NPV = 0)")), "Main-product price giving project NPV = 0"),
        ("Net present value (NPV)", money(k["NPV (project, after tax)"]), f"Project cash flows, {at}, at {k['Discount rate']*100:.2f} %"),
        ("Internal rate of return (IRR)", pct(k["IRR (project, after tax)"]), f"Project cash flows, {at}, unlevered"),
        ("Equity IRR", pct(k["Equity IRR"]) if k["Equity IRR"] is not None else "No loan financing included", "Levered equity cash flows"),
        ("Return on investment (ROI)", pct(k["ROI (average annual net profit / TCI)"]), "Average annual net profit / TCI"),
        ("Simple payback", yrs(k["Simple payback (years from start of operation)"]), "From start of operation"),
        ("Discounted payback", yrs(k["Discounted payback (years from start of operation)"]), "From start of operation"),
        ("Break-even sales (cash)", qty(k["Break-even sales volume (cash)"]) + (f" ({k['Break-even as % of capacity (cash)']*100:.1f} % of capacity)" if k["Break-even as % of capacity (cash)"] is not None else ""), "Q = F / (p - v)"),
        ("Break-even sales (incl. depreciation)", qty(k["Break-even sales volume (incl. depreciation)"]) + (f" ({k['Break-even as % of capacity (incl. depreciation)']*100:.1f} % of capacity)" if k["Break-even as % of capacity (incl. depreciation)"] is not None else ""), "Q = (F + D) / (p - v)"),
    ]
    return pd.DataFrame(rows, columns=["Indicator", "Value", "Basis"])


CF_COLS = ["k (end of year)", "Phase", "Total revenue", "Total cash OPEX", "Start-up / overhaul / decommissioning",
           "Depreciation", "Gain (loss) on disposal", "Taxable income (project)", "Income tax (project)", "Fixed capital",
           "Land purchase", "Working capital", "Salvage value", "Land recovery", "Working capital recovery",
           "Project net cash flow", "Cumulative project cash flow", "Discounted project cash flow",
           "Net profit (after tax)", "Loan draw", "Interest", "Principal repayment", "Loan fee", "Equity net cash flow"]
# rows shown only when they are not zero in every year (the disposal row is kept whenever it affects taxable income)
CF_OPTIONAL = {"Gain (loss) on disposal", "Land purchase", "Land recovery", "Start-up / overhaul / decommissioning",
               "Salvage value", "Loan draw", "Interest", "Principal repayment", "Loan fee", "Equity net cash flow"}


def cf_table(p, res):
    cols = []
    fin_on = (p.get("options") or {}).get("include_financing", True) and (p.get("financing", {}).get("debt_share") or 0) > 0
    for c in CF_COLS:
        if c not in res.cf:
            continue
        if c in ("Loan draw", "Interest", "Principal repayment", "Loan fee", "Equity net cash flow") and not fin_on:
            continue
        if c in CF_OPTIONAL and not (res.cf[c].abs() > 0.5).any():
            continue
        cols.append(c)
    return res.cf[cols].copy()


def build_xlsx(p, res, extras=None, run_info=None):
    run_info = run_info or {}
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as xw:
        from . import analysis as _an
        desc = run_info.get("description")
        if desc is None:
            from .workflow import describe_run
            desc = describe_run(p, res)
        head = [f"Run {run_info['id']} of {run_info['time']}" if run_info.get("id") else f"Generated {date.today().isoformat()}",
                "All sheets in this workbook come from this one run."] + list(desc)
        pd.DataFrame({"Run description": head}).to_excel(xw, sheet_name="Run", index=False)
        ch = run_info.get("changes")
        if isinstance(ch, pd.DataFrame) and len(ch):
            ch.to_excel(xw, sheet_name="Changes from original", index=False)
        kpi_table(res, p).to_excel(xw, sheet_name="KPIs", index=False)
        _an.basis_rows(p, res).to_excel(xw, sheet_name="Basis", index=False)
        rt = run_info.get("rate_table")
        (rt if rt is not None else _an.rate_table(p)).to_excel(xw, sheet_name="Hurdle rates", index=False)
        inputs_table(p).to_excel(xw, sheet_name="Inputs", index=False)
        res.trace["capex"].to_excel(xw, sheet_name="CAPEX", index=False)
        res.trace["variable"].to_excel(xw, sheet_name="Variable OPEX", index=False)
        res.trace["fixed"].to_excel(xw, sheet_name="Fixed OPEX", index=False)
        res.trace["depreciation"].to_excel(xw, sheet_name="Depreciation", index=False)
        res.cf.to_excel(xw, sheet_name="Cash flow", index=False)
        for name, df in (extras or {}).items():
            if isinstance(df, pd.DataFrame):
                df.to_excel(xw, sheet_name=name[:31], index=False)
        src = load_sources()
        pd.DataFrame([{"id": k, **v} for k, v in src.items() if not k.startswith("_")]).to_excel(xw, sheet_name="Sources", index=False)
        pd.DataFrame({"project_json": [json.dumps(p)]}).to_excel(xw, sheet_name="Project JSON", index=False)
    return bio.getvalue()


def build_pdf(p, res, figs=None, extras=None, ai_notes=None, run_info=None):
    """figs: dict name -> plotly figure; extras: dict name -> DataFrame."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)
    ss = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=ss["Normal"], fontSize=7.5, leading=9)
    body = ParagraphStyle("body", parent=ss["Normal"], fontSize=9, leading=11.5)
    from . import theme as TH
    ink, teal, copper = colors.HexColor(TH.INK), colors.HexColor(TH.TEAL), colors.HexColor(TH.COPPER)
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName="Times-Bold", fontSize=20, leading=24, textColor=ink,
                        alignment=0)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Times-Bold", fontSize=14, leading=17, textColor=teal,
                        spaceBefore=10)
    small.textColor = ink
    body.textColor = ink
    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title=f"Preliminary feasibility assessment - {p['meta'].get('name')}")
    W = A4[0] - 3.2 * cm
    st = []

    def table(df, widths=None, font=7.5):
        data = [[Paragraph(str(c), small) for c in df.columns]] + \
               [[Paragraph(_fmt(v) if not isinstance(v, str) else v, small) for v in row] for row in df.values.tolist()]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F3EEE4")),
                               ("LINEBELOW", (0, 0), (-1, 0), 0.8, copper),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8CFBF")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, -1), font)]))
        return t

    k = res.kpi
    run_info = run_info or {}
    from . import analysis as _an
    opts = p.get("options") or {}
    rid = f"Run {run_info['id']} of {run_info['time']}" if run_info.get("id") else f"Generated {date.today().isoformat()}"
    st += [Paragraph("Preliminary Techno-Economic Feasibility Assessment", h1),
           Paragraph(f"<b>{p['meta'].get('name')}</b><br/>Industry: {p['meta'].get('industry', '')} | Product: "
                     f"{p['meta'].get('product', '')} | Location: {load_locations().get(p['meta'].get('location', 'custom'), {}).get('name', p['meta'].get('location', ''))} | Currency: {k['currency']}<br/>"
                     f"<b>{rid}</b>. Every number, table and chart in this document comes from this one run of the "
                     "deterministic engine.", body),
           Spacer(1, 6),
           Paragraph("<b>Status of this document.</b> Screening-level estimate for an investor's go/no-go decision before a "
                     "detailed study. Each input is labelled as verified source data, value from course files, user-defined "
                     "assumption, derived value or AI-generated estimate. Results are only as reliable as these inputs.", body),
           Spacer(1, 6), Paragraph("1. Key results", h2), table(kpi_table(res, p), [5.5 * cm, 4.5 * cm, W - 10 * cm])]
    changes = run_info.get("changes")
    changed = isinstance(changes, pd.DataFrame) and len(changes) > 0
    notes = p.get("case_notes", {}) or {}
    concl = notes.get("conclusion")
    if concl:
        lab = ("Conclusion written for the original example inputs" if changed
               else "Conclusion (conditional preliminary assessment)")
        extra = (" <i>This run uses changed inputs (listed in section 2), so check whether the conclusion still holds "
                 "against the results above.</i>") if changed else ""
        st += [Spacer(1, 4), Paragraph(f"<b>{lab}:</b> " + concl + extra, body)]
    st += [Spacer(1, 4), Paragraph("<b>Basis of these results</b>", body),
           table(_an.basis_rows(p, res), [4.5 * cm, W - 4.5 * cm])]
    rt = run_info.get("rate_table")
    if rt is None:
        rt = _an.rate_table(p)
    rtd = pd.DataFrame({"Hurdle rate": [f"{r*100:.1f} %" for r in rt["Hurdle rate"]], "Run": rt["Run"],
                        f"NPV ({k['currency']} M)": [f"{v/1e6:,.3f}" for v in rt["Project NPV"]],
                        "IRR": ["Not defined" if v is None or v != v else f"{v*100:.2f} %" for v in rt["IRR"]],
                        "NPV >= 0?": rt["Meets criterion (NPV >= 0)"],
                        f"MSP ({k['currency']}/{k['product_unit']})": [num(v) if v is not None else "n/a" for v in rt["MSP (NPV = 0)"]],
                        "Re-checked from cash flows": ["OK" if ok else "MISMATCH" for ok in rt["Check passed"]]})
    st += [Spacer(1, 4), Paragraph("<b>Result at different hurdle rates</b> (all other inputs as in this run)", body), table(rtd)]
    grp = notes.get("compare_group")
    if grp:
        gr, ga = run_info.get("group") or _an.group_comparison(grp)
        piv = gr.pivot_table(index="Run", columns="Hurdle rate", values="Project NPV", sort=False)
        piv.columns = [f"NPV at {c*100:.1f} % (M)" for c in piv.columns]
        piv = (piv / 1e6).round(3).reset_index()
        irr = gr.groupby("Run", sort=False)["IRR"].first()
        piv["IRR"] = [f"{irr[r]*100:.2f} %" for r in piv["Run"]]
        st += [Spacer(1, 4), Paragraph("<b>Original example runs at the same hurdle rates</b> (saved example inputs, not "
                                       "this run's edits; not a pure location comparison: tax, loss treatment, escalation, "
                                       "construction time and customs/VAT differ; 'Duqm with incentives' assumes eligibility "
                                       "is documented, which is not verified)", body),
               table(piv), Spacer(1, 3), table(ga)]
    if res.warnings:
        st += [Spacer(1, 4), Paragraph("<b>Engine warnings:</b> " + " ".join(res.warnings), body)]
    st += [Paragraph("2. Description of this run", h2)]
    desc = run_info.get("description")
    if desc is None:
        from .workflow import describe_run
        desc = describe_run(p, res)
    st += [Paragraph("• " + d, body) for d in desc]
    if changed:
        st += [Spacer(1, 4), Paragraph("<b>Inputs changed from the original example</b> (the original values remain in the "
                                       "saved example and in the input register history)", body),
               table(changes, [5.5 * cm, 4.5 * cm, W - 10 * cm])]
    if notes.get("description"):
        st += [Spacer(1, 4), Paragraph("<b>Background of the example</b>" + (" (describes the original inputs)" if changed else ""), body),
               Paragraph(notes["description"], body)]
        for m in notes.get("modelling_choices", []):
            st.append(Paragraph("• " + m, body))
    from .charts import for_print
    for name, fig in (figs or {}).items():
        if fig is None:
            continue
        try:   # Kaleido needs a Chrome/Chromium browser on the host
            fp = for_print(fig, 820)
            h = int(fig.layout.height or 440)
            png = fp.to_image(format="png", width=820, height=h, scale=2)
        except Exception as exc:
            st.append(Paragraph(f"[Chart '{name}' could not be rendered on this server ({type(exc).__name__}); "
                                "the same chart is shown in the app.]", body))
            continue
        img = Image(io.BytesIO(png), width=W, height=W * h / 820)
        st += [Spacer(1, 8), KeepTogether([img])]
    st += [PageBreak(), Paragraph("3. Inputs, status and sources", h2)]
    it = inputs_table(p)[["Input", "Unit", "Value", "Status", "Source", "Accessed", "Conditions / notes"]]
    st.append(table(it, [3.4 * cm, 2.6 * cm, 2.0 * cm, 2.3 * cm, 3.6 * cm, 1.6 * cm, W - 15.5 * cm], 6.5))
    st += [Paragraph("4. Annual cash flows (" + k["currency"] + ")", h2)]
    cf = cf_table(p, res)
    cfT = cf.set_index("k (end of year)").T
    cfT = cfT.map(lambda v: f"{v/1e6:,.3f}" if isinstance(v, (int, float)) else str(v))
    cfT.insert(0, "Item (millions)", cfT.index)
    chunk = 9
    cols = list(cfT.columns[1:])
    for s in range(0, len(cols), chunk):
        sub = cfT[["Item (millions)"] + cols[s:s + chunk]]
        sub.columns = ["Item (millions)"] + [f"k={c}" for c in cols[s:s + chunk]]
        st += [table(sub, [4.2 * cm] + [(W - 4.2 * cm) / len(cols[s:s + chunk])] * len(cols[s:s + chunk]), 6), Spacer(1, 4)]
    for name, df in (extras or {}).items():
        if isinstance(df, pd.DataFrame) and len(df):
            st += [Paragraph(name, h2), table(df.map(lambda v: _fmt(v) if not isinstance(v, str) else v), None, 6.5)]
    if notes.get("source_discrepancies"):
        st += [Paragraph("Source discrepancies noted", h2)] + [Paragraph("• " + d, body) for d in notes["source_discrepancies"]]
    st += [Paragraph("5. Limitations and risks", h2)] + [Paragraph("• " + x, body) for x in LIMITATIONS]
    if ai_notes:
        st += [Paragraph("6. AI-assisted interpretation (advisory; generated text, verify before use)", h2),
               Paragraph(ai_notes.replace("\n", "<br/>"), body)]
    src = load_sources()
    used = {i.get("source") for sec in ("capex", "variable_costs", "fixed_costs", "products") for i in p.get(sec, [])}
    used |= {v.get("source") for v in p.get("provenance", {}).values()}
    used |= {p.get("land", {}).get("source")}
    used.discard(None)
    st += [Paragraph("Sources", h2)] + [Paragraph(f"[{s}] {src[s]['name']}. {src[s].get('url', '')} (accessed {src[s].get('accessed', '')})", small)
                                       for s in sorted(used) if s in src]
    doc.build(st)
    return bio.getvalue()
