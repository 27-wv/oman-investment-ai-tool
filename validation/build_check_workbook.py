"""Independent spreadsheet check.

Builds an Excel workbook with LIVE FORMULAS for each case, directly from the
case JSON inputs. It does not import or call the app's engine (tea/engine.py):
every line item is an Excel formula a reviewer can inspect cell by cell.
LibreOffice then recalculates the workbook, and compare.py reads the values
and compares them with the engine's results.

Simplification (stated in the results): tax-loss carry-forward is modelled as
a pool without expiry; compare.py reports whether expiry would bind.
"""
import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L

HERE = Path(__file__).resolve().parent
CASES = HERE.parent / "cases"

MACRS = {3: [0.3333, 0.4445, 0.1481, 0.0741], 5: [0.2, 0.32, 0.192, 0.1152, 0.1152, 0.0576],
         7: [0.1429, 0.2449, 0.1749, 0.1249, 0.0893, 0.0892, 0.0893, 0.0446],
         10: [0.1, 0.18, 0.144, 0.1152, 0.0922, 0.0737, 0.0655, 0.0655, 0.0656, 0.0655, 0.0328]}
OMAN_DEFAULT = {"equipment": ("db", 0.15), "heavy": ("db", 0.3333), "buildings": ("sl", 0.04),
                "industrial_buildings": ("sl", 0.08), "infrastructure": ("sl", 0.10)}
BOLD = Font(bold=True)
INP = PatternFill("solid", fgColor="FFF2CC")


def build_sheet(wb, name, p):
    ws = wb.create_sheet(name[:31])
    r = [1]                               # current row
    cells = {}

    def inp(key, label, value):
        ws.cell(r[0], 1, label)
        c = ws.cell(r[0], 2, value)
        c.fill = INP
        cells[key] = f"$B${r[0]}"
        r[0] += 1
        return cells[key]

    t, tim, tax = p["technical"], p["timing"], p["tax"]
    C = int(tim.get("construction_years") or 1)
    N = int(tim["operating_years"])
    T = C - 1 + N
    K = T + 1
    ws.cell(r[0], 1, f"Independent check - {p['meta']['name']}").font = BOLD; r[0] += 2
    ws.cell(r[0], 1, "INPUTS (yellow = typed from case JSON)").font = BOLD; r[0] += 1
    cap = inp("cap", "Nameplate capacity", t["nameplate_capacity"])
    util = inp("util", "Utilisation", t.get("utilization", 1))
    yl = inp("yield", "Yield", t.get("yield", 1))
    loss = inp("loss", "Losses", t.get("losses", 0) or 0)
    sell = inp("sell", "Sell-through", t.get("sell_through", 1) or 1)
    rate = inp("i", "Discount rate", p["discount"]["rate"])
    cit = inp("t", "Income tax rate", tax["cit_rate"])
    vat = inp("vat", "VAT rate", tax.get("vat_rate", 0) or 0)
    nr = inp("nr", "Non-recoverable VAT share", 0 if tax.get("vat_zero_rated_inputs") else (tax.get("vat_nonrecoverable_share", 0) or 0))
    duty = inp("duty", "Customs rate", tax.get("customs_rate", 0) or 0)
    exc = inp("exc", "Customs exempt capex (1/0)", 1 if tax.get("customs_exempt_capex") else 0)
    exi = inp("exi", "Customs exempt inputs (1/0)", 1 if tax.get("customs_exempt_inputs") else 0)
    esc = p.get("escalation", {})
    e = {k: inp("e_" + k, f"Escalation {k}", esc.get(k, 0) or 0)
         for k in ("product_price", "raw_materials", "utilities", "labour", "other_opex", "capex")}
    main = [x for x in p["products"] if x.get("is_main")][0]
    price = inp("price", "Main product price", main["price"])
    byp = [(inp(f"byr{i}", f"By-product ratio {b['label']}", b.get("ratio_to_main") or 0),
            inp(f"byp{i}", f"By-product price {b['label']}", b.get("price") or 0))
           for i, b in enumerate(x for x in p["products"] if not x.get("is_main"))]
    oth = inp("oth", "Other income", p.get("other_income", 0) or 0)

    # CAPEX block
    r[0] += 1; ws.cell(r[0], 1, "CAPEX ITEMS").font = BOLD; r[0] += 1
    hdr = ["Item", "Basis", "Value", "Group", "Class", "Imported", "VATable", "Amount", "Duty", "NR VAT", "Total"]
    for j, h in enumerate(hdr):
        ws.cell(r[0], 1 + j, h).font = BOLD
    r[0] += 1
    first = r[0]
    items = p["capex"]
    last = first + len(items) - 1
    for it in items:
        row = r[0]
        b = it.get("basis") or "abs"
        for j, v in enumerate([it["label"], b, it["value"], it.get("group"), it.get("dep_class") or "equipment",
                               it.get("imported_share") or 0, 0 if it.get("vatable") is False else 1]):
            ws.cell(row, 1 + j, v)
        eqsum = f'SUMIFS($C${first}:$C${last},$B${first}:$B${last},"abs",$D${first}:$D${last},"Equipment")'
        if b == "abs":
            ws.cell(row, 8, f"=C{row}")
        elif b == "pct_equipment":
            ws.cell(row, 8, f"=C{row}*{eqsum}")
        else:
            ws.cell(row, 8, f'=C{row}*SUMIF($B${first}:$B${last},"<>pct_direct",$H${first}:$H${last})')
        ws.cell(row, 9, f"=H{row}*F{row}*{duty}*(1-{exc})")
        ws.cell(row, 10, f"=H{row}*{vat}*{nr}*G{row}")
        ws.cell(row, 11, f"=H{row}+I{row}+J{row}")
        r[0] += 1
    fci = inp("fci", "FCI (base-year) = SUM(Total)", f"=SUM(K{first}:K{last})")
    ws[fci.replace("$", "")].fill = PatternFill()

    # year header
    r[0] += 1
    yr = r[0]
    ws.cell(yr, 1, "k (end of year)").font = BOLD
    for k in range(K):
        ws.cell(yr, 2 + k, k).font = BOLD
    r[0] += 1
    rows = {}

    def line(key, label, f):
        """f(k, col, prevcol) -> formula string or number."""
        rows[key] = r[0]
        ws.cell(r[0], 1, label)
        for k in range(K):
            col = L(2 + k)
            prev = L(1 + k) if k > 0 else None
            v = f(k, col, prev)
            ws.cell(r[0], 2 + k, v)
        r[0] += 1
        return rows[key]

    def ref(key, col):
        return f"{col}{rows[key]}"

    line("op", "Operating flag", lambda k, c, pc: 1 if C <= k <= T else 0)
    ramp = t.get("ramp_up") or []
    line("ramp", "Ramp-up factor", lambda k, c, pc: (ramp[k - C] if 0 <= k - C < len(ramp) else 1) if C <= k <= T else 0)
    for key in e:
        line("f_" + key, f"Escalation factor {key}", lambda k, c, pc, key=key: f"=(1+{e[key]})^{c}${yr}")
    line("gross", "Gross production", lambda k, c, pc: f"={cap}*{util}*{ref('ramp', c)}*{ref('op', c)}")
    line("sales", "Sales volume", lambda k, c, pc: f"={ref('gross', c)}*{yl}*(1-{loss})*{sell}")
    byterm = "".join(f"+{a}*{b}" for a, b in byp)
    line("rev", "Revenue", lambda k, c, pc: f"={ref('sales', c)}*({price}{byterm})*{ref('f_product_price', c)}+{oth}*{ref('op', c)}*{ref('f_product_price', c)}")

    # variable costs
    var_keys = []
    for i, v in enumerate(p.get("variable_costs", [])):
        cons = inp(f"vc{i}", f"Consumption {v['label']}", v["specific_consumption"])
        pr = inp(f"vp{i}", f"Price {v['label']}", v["unit_price"])
        im = v.get("imported_share") or 0
        vt = 0 if v.get("vatable") is False else 1
        q = "gross" if (v.get("basis") or "gross") == "gross" else "sales"
        ek = v.get("esc") or "raw_materials"
        # inputs were appended at r: move the line below
        var_keys.append(("var%d" % i, cons, pr, im, vt, q, ek, v["label"]))
    for key, cons, pr, im, vt, q, ek, lab in var_keys:
        line(key, f"Variable: {lab}", lambda k, c, pc, cons=cons, pr=pr, im=im, vt=vt, q=q, ek=ek:
             f"={ref(q, c)}*{cons}*{pr}*(1+{im}*{duty}*(1-{exi})+{vat}*{nr}*{vt})*{ref('f_' + ek, c)}")
    line("var", "Total variable OPEX", lambda k, c, pc: "=" + ("+".join(ref(x[0], c) for x in var_keys) or "0"))

    fix_keys = []
    for i, f in enumerate(p.get("fixed_costs", [])):
        b = f.get("basis") or "abs"
        if b == "abs":
            amt = inp(f"fx{i}", f"Fixed {f['label']}", f["value"])
        elif b == "pct_fci":
            amt = inp(f"fx{i}", f"Fixed {f['label']} (= share x FCI)", f"={f['value']}*{fci}")
        else:
            amt = inp(f"fx{i}", f"Fixed {f['label']} (= n x salary x (1+benefits))",
                      f"={f['headcount']}*{f['salary']}*(1+{f.get('benefits_share') or 0})")
        vt = f"*(1+{vat}*{nr})" if f.get("vatable") is True else ""
        fix_keys.append((f"fix{i}", amt, vt, f.get("esc") or "other_opex", f["label"]))
    land = p.get("land") or {}
    if (land.get("mode") or "lease") == "lease" and (land.get("area_m2") or 0) * (land.get("lease_rate") or 0) > 0:
        amt = inp("lease", "Land lease = area x rate", f"={land['area_m2']}*{land['lease_rate']}")
        fix_keys.append(("lease", amt, "", "other_opex", "Land lease"))
    for key, amt, vt, ek, lab in fix_keys:
        line(key, f"Fixed: {lab}", lambda k, c, pc, amt=amt, vt=vt, ek=ek: f"={amt}{vt}*{ref('f_' + ek, c)}*{ref('op', c)}")
    line("fix", "Total fixed OPEX", lambda k, c, pc: "=" + ("+".join(ref(x[0], c) for x in fix_keys) or "0"))
    line("opex", "Total cash OPEX", lambda k, c, pc: f"={ref('var', c)}+{ref('fix', c)}")

    # one-offs
    su = inp("su", "Start-up cost", (p.get("startup") or {}).get("amount", 0) or 0)
    ov = inp("ov", "Overhaul amount", (p.get("overhaul") or {}).get("amount", 0) or 0)
    oi = int((p.get("overhaul") or {}).get("interval_years", 0) or 0)
    dc = inp("dc", "Decommissioning", (p.get("end_of_life") or {}).get("decommissioning_cost", 0) or 0)
    line("oneoff", "Start-up + overhaul + decommissioning",
         lambda k, c, pc: f"={su}*{ref('f_capex', c)}*{1 if k == C - 1 else 0}"
                          f"+{ov}*{ref('f_other_opex', c)}*{1 if (oi and C <= k < T and (k - C + 1) % oi == 0) else 0}"
                          f"+{dc}*{ref('f_other_opex', c)}*{1 if k == T else 0}")

    # capex timing
    ph = tim.get("capex_phasing") or [1.0 / C] * C
    s = sum(ph)
    ph = [x / s for x in ph]
    line("phase", "CAPEX phasing", lambda k, c, pc: ph[k] if k < C else 0)
    line("capex", "Fixed capital spending", lambda k, c, pc: f"={fci}*{ref('phase', c)}*{ref('f_capex', c)}")
    lastcol = L(1 + K)
    nomf = inp("nomf", "Nominal factor = SUMPRODUCT(phasing, capex escalation)",
               f"=SUMPRODUCT(B{rows['phase']}:{lastcol}{rows['phase']},B{rows['f_capex']}:{lastcol}{rows['f_capex']})")
    lp = land.get("purchase_cost", 0) if land.get("mode") == "purchase" else 0
    lr = (land.get("recovery_share", 1) or 0) if land.get("mode") == "purchase" else 0
    line("land", "Land purchase", lambda k, c, pc: lp if k == 0 else 0)
    line("landrec", "Land recovery", lambda k, c, pc: lp * lr if k == T else 0)

    # working capital
    wc = p.get("working_capital") or {}
    if (wc.get("method") or "abs") == "abs":
        wca = inp("wc", "Working capital", wc.get("value", 0) or 0)
    elif wc["method"] == "months_opex":
        # steady-state base-year OPEX: variable at full output + fixed base
        terms = []
        for key, cons, pr, im, vt, q, ek, lab in var_keys:
            qty = f"{cap}*{util}" if q == "gross" else f"{cap}*{util}*{yl}*(1-{loss})*{sell}"
            terms.append(f"{qty}*{cons}*{pr}*(1+{im}*{duty}*(1-{exi})+{vat}*{nr}*{vt})")
        terms += [f"{amt}{vt}" for key, amt, vt, ek, lab in fix_keys]
        wca = inp("wc", "Working capital = months/12 x steady OPEX", f"={wc['value']}/12*(" + "+".join(terms) + ")")
    else:
        wca = inp("wc", "Working capital = share x steady revenue",
                  f"={wc['value']}*({cap}*{util}*{yl}*(1-{loss})*{sell}*({price}{byterm})+{oth})")
    wcr = wc.get("recovery_share", 1)
    line("wc", "Working capital investment", lambda k, c, pc: f"={wca}" if k == C - 1 else 0)
    line("wcrec", "Working capital recovery", lambda k, c, pc: f"={wca}*{wcr}" if k == T else 0)

    # depreciation per class
    classes = {}
    for it in items:
        classes.setdefault(it.get("dep_class") or "equipment", True)
    dcls = (p.get("depreciation") or {}).get("classes", {})
    salv = (p.get("end_of_life") or {}).get("salvage_share", {}) or {}
    first_r, last_r = first, last
    dep_rows, mv_terms, bv_terms = [], [], []
    for cl in classes:
        cfg = dcls.get(cl)
        if cfg is None:
            m, rt = OMAN_DEFAULT[cl]
            cfg = {"method": m, "rate": rt}
        basis = inp(f"basis_{cl}", f"Depreciable basis {cl} = SUMIF(class) x nominal factor",
                    f'=SUMIF($E${first_r}:$E${last_r},"{cl}",$K${first_r}:$K${last_r})*{nomf}')
        meth = cfg["method"]
        key = f"dep_{cl}"
        if meth == "macrs":
            rates = MACRS[int(cfg["macrs_class"])]
            def f(k, c, pc, rates=rates, basis=basis):
                j = k - C
                if not (C <= k <= T) or j >= len(rates):
                    return 0
                rr = rates[j] / 2 if (k == T and N < len(rates)) else rates[j]
                return f"={basis}*{rr}"
        elif meth == "db":
            def f(k, c, pc, cfg=cfg, basis=basis, key=key):
                if not (C <= k <= T):
                    return 0
                prevsum = f"SUM($B{r[0]}:{pc}{r[0]})" if pc else "0"
                return f"={cfg['rate']}*({basis}-{prevsum})"
        elif meth == "sl":
            life = cfg.get("life") or 1 / cfg["rate"]
            ss = cfg.get("sl_salvage_share") or 0
            def f(k, c, pc, life=life, ss=ss, basis=basis):
                if not (C <= k <= T):
                    return 0
                prevsum = f"SUM($B{r[0]}:{pc}{r[0]})" if pc else "0"
                return f"=MIN({basis}*(1-{ss})/{life},{basis}*(1-{ss})-{prevsum})"
        else:
            def f(k, c, pc):
                return 0
        line(key, f"Depreciation {cl} ({meth})", f)
        dep_rows.append(key)
        bv_terms.append(f"({basis}-SUM(B{rows[key]}:{lastcol}{rows[key]}))")
        mv_terms.append(f"{salv.get(cl, 0) or 0}*{basis}")
    line("dep", "Total depreciation", lambda k, c, pc: "=" + "+".join(ref(x, c) for x in dep_rows))
    line("mv", "Salvage (market) value", lambda k, c, pc: ("=" + "+".join(mv_terms)) if k == T else 0)
    line("gain", "Gain (loss) on disposal incl. land",
         lambda k, c, pc: (f"={ref('mv', c)}-(" + "+".join(bv_terms) + f")+{ref('landrec', c)}-{lp}") if k == T else 0)
    line("ti", "Taxable income", lambda k, c, pc: f"={ref('rev', c)}-{ref('opex', c)}-{ref('oneoff', c)}-{ref('dep', c)}+{ref('gain', c)}")

    hol = int(tax.get("holiday_years") or 0) if tax.get("holiday_eligibility_documented") else 0
    minr = 0.15 if tax.get("pillar2_in_scope") else 0
    line("hol", "In tax exemption period (1/0)", lambda k, c, pc: 1 if (C <= k < C + hol) else 0)
    if tax.get("loss_mode") == "immediate":
        line("tax", "Income tax", lambda k, c, pc: f"=IF({ref('hol', c)}=1,MIN({cit},{minr}),{cit})*{ref('ti', c)}")
    else:
        # pool without expiry; exempt years neither pay tax nor absorb losses
        def poolf(k, c, pc):
            prev = f"{pc}{r[0]}" if pc else "0"
            return (f"=IF({ref('hol', c)}=1,{prev}+MAX(0,-{ref('ti', c)}),MAX(0,{prev}-{ref('ti', c)}))")
        line("pool", "Loss pool carried forward (no expiry)", poolf)
        line("tax", "Income tax", lambda k, c, pc: (f"=IF({ref('hol', c)}=1,{minr}*MAX(0,{ref('ti', c)}),"
                                                    f"{cit}*MAX(0,{ref('ti', c)}-{(pc + str(rows['pool'])) if pc else '0'}))"))
    line("cf", "PROJECT NET CASH FLOW",
         lambda k, c, pc: f"={ref('rev', c)}-{ref('opex', c)}-{ref('oneoff', c)}-{ref('tax', c)}-{ref('capex', c)}"
                          f"-{ref('land', c)}-{ref('wc', c)}+{ref('mv', c)}+{ref('landrec', c)}+{ref('wcrec', c)}")
    ws.cell(rows["cf"], 1).font = BOLD
    line("cum", "Cumulative cash flow", lambda k, c, pc: f"={ref('cf', c)}" + (f"+{pc}{r[0]}" if pc else ""))
    fin = p.get("financing") or {}
    eq_cells = None
    if (fin.get("debt_share") or 0) > 0:
        ds = inp("ds", "Debt share", fin["debt_share"]); ir = inp("ir", "Interest rate", fin["interest_rate"])
        ten = int(fin["tenor_years"]); gr = int(fin.get("grace_years") or 0)
        fee = inp("fee", "Up-front fee", fin.get("upfront_fee") or 0)
        coe = inp("coe", "Cost of equity", fin.get("cost_of_equity") or p["discount"]["rate"])
        rs = C + gr
        line("draw", "Loan draw", lambda k, c, pc: f"={ds}*({ref('capex', c)}+{ref('land', c)}+{ref('wc', c)}+{su}*{ref('f_capex', c)}*{1 if k == C - 1 else 0})")
        line("bal0", "Opening loan balance", lambda k, c, pc: f"={pc}{r[0] + 4}" if pc else 0)
        line("int", "Interest", lambda k, c, pc: f"={ir}*{ref('bal0', c)}")
        rscol = L(2 + rs)
        line("pmt", "Annuity payment", lambda k, c, pc: f"=-PMT({ir},{ten},{rscol}{rows['bal0']})" if rs <= k < rs + ten else 0)
        line("prin", "Principal", lambda k, c, pc: f"=MIN({ref('pmt', c)}-{ref('int', c)},{ref('bal0', c)})" if rs <= k < rs + ten else 0)
        line("bal1", "Closing loan balance", lambda k, c, pc: f"={ref('bal0', c)}-{ref('prin', c)}+{ref('draw', c)}")
        lc = L(1 + K)
        line("fee", "Loan fee", lambda k, c, pc: f"={fee}*SUM($B{rows['draw']}:${lc}${rows['draw']})" if k == 0 else 0)
        line("til", "Taxable income (levered)", lambda k, c, pc: f"={ref('ti', c)}-{ref('int', c)}-{ref('fee', c)}")
        if tax.get("loss_mode") == "immediate":
            line("taxl", "Income tax (levered)", lambda k, c, pc: f"=IF({ref('hol', c)}=1,MIN({cit},{minr}),{cit})*{ref('til', c)}")
        else:
            def poolfl(k, c, pc):
                prev = f"{pc}{r[0]}" if pc else "0"
                return f"=IF({ref('hol', c)}=1,{prev}+MAX(0,-{ref('til', c)}),MAX(0,{prev}-{ref('til', c)}))"
            line("pooll", "Loss pool (levered)", poolfl)
            line("taxl", "Income tax (levered)", lambda k, c, pc: f"=IF({ref('hol', c)}=1,{minr}*MAX(0,{ref('til', c)}),{cit}*MAX(0,{ref('til', c)}-{(pc + str(rows['pooll'])) if pc else '0'}))")
        line("fcfe", "EQUITY NET CASH FLOW", lambda k, c, pc: f"={ref('cf', c)}+{ref('tax', c)}-{ref('taxl', c)}+{ref('draw', c)}-{ref('int', c)}-{ref('prin', c)}-{ref('fee', c)}")
        eq_cells = (rows["fcfe"], coe)
    r[0] += 1
    cfr = rows["cf"]
    ws.cell(r[0], 1, "NPV").font = BOLD
    ws.cell(r[0], 2, f"=B{cfr}+NPV({rate},C{cfr}:{lastcol}{cfr})")
    npv_cell = f"B{r[0]}"; r[0] += 1
    ws.cell(r[0], 1, "IRR").font = BOLD
    ws.cell(r[0], 2, f"=IRR(B{cfr}:{lastcol}{cfr},0.1)")
    irr_cell = f"B{r[0]}"; r[0] += 1
    eq = {}
    if eq_cells:
        fr, coe = eq_cells
        ws.cell(r[0], 1, "Equity NPV").font = BOLD
        ws.cell(r[0], 2, f"=B{fr}+NPV({coe},C{fr}:{lastcol}{fr})"); eq["npv"] = f"B{r[0]}"; r[0] += 1
        ws.cell(r[0], 1, "Equity IRR").font = BOLD
        ws.cell(r[0], 2, f"=IRR(B{fr}:{lastcol}{fr},0.1)"); eq["irr"] = f"B{r[0]}"; r[0] += 1
    ws.column_dimensions["A"].width = 52
    return {"sheet": ws.title, "npv": npv_cell, "irr": irr_cell, "cf_row": cfr, "tax_row": rows["tax"],
            "ti_row": rows["ti"], "rev_row": rows["rev"], "opex_row": rows["opex"], "dep_row": rows["dep"], "K": K, "equity": eq}


def main(out=HERE / "independent_check.xlsx"):
    wb = Workbook()
    wb.remove(wb.active)
    index = {}
    for f in sorted(CASES.glob("*.json")):
        p = json.loads(f.read_text())
        index[f.name] = build_sheet(wb, f.stem.replace("case", "c"), p)
        if p["tax"].get("holiday_years") and not p["tax"].get("holiday_eligibility_documented"):
            q = json.loads(f.read_text())
            q["tax"]["holiday_eligibility_documented"] = True
            q["meta"]["name"] += " [variant: exemption applied]"
            m = build_sheet(wb, (f.stem.replace("case", "c"))[:24] + "_hol", q)
            m["variant"] = "holiday"
            index[f.name + "#holiday"] = m
    wb.save(out)
    (HERE / "independent_check_index.json").write_text(json.dumps(index, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
