"""Compare the app engine with (a) the independent LibreOffice-recalculated
formula workbook and (b) published textbook / paper results.

Run:  python validation/build_check_workbook.py
      soffice --headless --calc --convert-to xlsx --outdir validation/recalc validation/independent_check.xlsx
      python validation/compare.py
"""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tea.engine import run  # noqa: E402
from tea.model import load_case  # noqa: E402


RATES = (0.07, 0.08, 0.088, 0.10)


def payback(cfs):
    cum = 0
    for k, c in enumerate(cfs):
        prev, cum = cum, cum + c
        if k and cum >= 0 > prev:
            return k - 1 + (-prev) / c
    return None


def expiry_binds(p, ti, years):
    """Hand check of 5-year expiry: FIFO pool; True if any loss would expire unused."""
    pool = []
    hol = int(p["tax"].get("holiday_years") or 0) if p["tax"].get("holiday_eligibility_documented") else 0
    C = int(p["timing"].get("construction_years") or 1)
    for k, x in enumerate(ti):
        exempt = C <= k < C + hol
        for item in pool:
            if item[1] is not None and item[1] < k and item[0] > 1e-6:
                return True
        if x < 0:
            pool.append([-x, None if exempt else k + years])
        elif not exempt:
            for item in pool:
                use = min(item[0], x); item[0] -= use; x -= use
    return False


def main():
    idx = json.loads((HERE / "independent_check_index.json").read_text())
    wb = load_workbook(HERE / "recalc" / "independent_check.xlsx", data_only=True)
    lines = ["# Independent validation results", "",
             "Engine = `tea/engine.py` (the app). Spreadsheet = `validation/independent_check.xlsx`, built from the case JSON "
             "inputs with live Excel formulas (no engine code), recalculated by LibreOffice Calc. "
             "Tolerance: |difference| < 0.01 % of the largest cash flow.", ""]
    summary = []
    rate_rows = []
    for fname, meta in idx.items():
        p = load_case(HERE.parent / "cases" / fname.split("#")[0])
        if meta.get("variant") == "holiday":
            p["tax"]["holiday_eligibility_documented"] = True
            p["meta"]["name"] += " [variant: exemption applied]"
        res = run(p)
        ws = wb[meta["sheet"]]
        K = meta["K"]
        row = lambda r: [ws.cell(r, 2 + k).value or 0.0 for k in range(K)]
        xs_cf, xs_tax, xs_ti = row(meta["cf_row"]), row(meta["tax_row"]), row(meta["ti_row"])
        en_cf = list(res.cf["Project net cash flow"][:K])
        en_tax = list(res.cf["Income tax (project)"][:K])
        scale = max(abs(x) for x in en_cf)
        d_cf = max(abs(a - b) for a, b in zip(xs_cf, en_cf))
        d_tax = max(abs(a - b) for a, b in zip(xs_tax, en_tax))
        x_npv, x_irr = ws[meta["npv"]].value, ws[meta["irr"]].value
        e_npv, e_irr = res.kpi["NPV (project, after tax)"], res.kpi["IRR (project, after tax)"]
        x_pb = payback(xs_cf)
        e_pb = res.kpi["Simple payback (years from k=0)"]
        binds = (p["tax"].get("loss_mode") != "immediate" and
                 expiry_binds(p, xs_ti, int(p["tax"].get("loss_carryforward_years") or 5)))
        ok = d_cf < 1e-4 * scale and abs(x_npv - e_npv) < 1e-4 * scale and \
            ((x_irr is None and e_irr is None) or abs((x_irr or 0) - (e_irr or 0)) < 1e-5)
        status = "AGREE" if ok else ("DIFFERS - loss expiry binds (not modelled in sheet)" if binds else "DIFFERS")
        eqtxt = []
        if meta.get("equity"):
            xe_npv, xe_irr = ws[meta["equity"]["npv"]].value, ws[meta["equity"]["irr"]].value
            ee_npv, ee_irr = res.kpi["Equity NPV"], res.kpi["Equity IRR"]
            eqok = abs(xe_npv - ee_npv) < 1e-4 * scale and abs(xe_irr - ee_irr) < 1e-5
            ok = ok and eqok
            status = "AGREE" if ok else status if status != "AGREE" else "DIFFERS (equity)"
            eqtxt = [f"| Equity NPV | {ee_npv:,.2f} | {xe_npv:,.2f} | {ee_npv - xe_npv:,.4f} |",
                     f"| Equity IRR | {ee_irr*100:.4f} % | {xe_irr*100:.4f} % | {(ee_irr - xe_irr)*100:.6f} pp |"]
        summary.append((fname, e_npv, x_npv, e_irr, x_irr, d_cf, status))
        if meta.get("variant") != "holiday":
            for r in RATES:
                q = json.loads(json.dumps(p)); q["discount"]["rate"] = r
                en = run(q, compute_msp=False).kpi["NPV (project, after tax)"]
                xn = sum(c / (1 + r) ** k for k, c in enumerate(xs_cf))
                rate_rows.append((fname, r, en, xn, abs(en - xn) < 1e-4 * scale, status))
        lines += [f"## {p['meta']['name']}", f"File: `cases/{fname}`", "",
                  "| Indicator | Engine (app) | Independent spreadsheet | Difference |", "|---|---|---|---|",
                  f"| NPV | {e_npv:,.2f} | {x_npv:,.2f} | {e_npv - x_npv:,.4f} |",
                  f"| IRR | {e_irr if e_irr is None else f'{e_irr*100:.4f} %'} | {x_irr if x_irr is None else f'{x_irr*100:.4f} %'} | "
                  f"{'' if (e_irr is None or x_irr is None) else f'{(e_irr - x_irr)*100:.6f} pp'} |",
                  f"| Simple payback from k=0 (yr) | {e_pb if e_pb is None else f'{e_pb:.4f}'} | {x_pb if x_pb is None else f'{x_pb:.4f}'} | |",
                  *eqtxt,
                  f"| Max. abs. difference in annual net cash flow | | | {d_cf:,.6f} |",
                  f"| Max. abs. difference in annual income tax | | | {d_tax:,.6f} |", "",
                  f"Loss carry-forward expiry binding (hand check): {'yes' if binds else 'no'}. **Result: {status}.**", ""]
        pub = p.get("case_notes", {}).get("published_results")
        if pub:
            lines += ["Published results in the source:", ""] + [f"- {k}: {v}" for k, v in pub.items()] + [""]
    lines += ["## Summary", "", "| Case | Engine NPV | Sheet NPV | Engine IRR | Sheet IRR | Max CF diff | Status |",
              "|---|---|---|---|---|---|---|"]
    for f, a, b, c, d, e, s in summary:
        lines.append(f"| {f} | {a:,.0f} | {b:,.0f} | {'' if c is None else f'{c*100:.3f} %'} | "
                     f"{'' if d is None else f'{d*100:.3f} %'} | {e:,.4f} | {s} |")
    lines += ["", "## NPV at the hurdle-rate sensitivity values", "",
              "Engine NPV re-run at each rate versus the NPV of the spreadsheet's own cash-flow row discounted at that rate "
              "(the cash flows do not depend on the discount rate).", "",
              "| Case | Rate | Engine NPV | Spreadsheet NPV | Agree |", "|---|---|---|---|---|"]
    for f, r, a, b, ok, s in rate_rows:
        lines.append(f"| {f} | {r*100:.1f} % | {a:,.0f} | {b:,.0f} | {'yes' if ok else ('no - ' + s if s != 'AGREE' else 'no')} |")
    (HERE / "validation_results.md").write_text("\n".join(lines))
    print("\n".join(lines[-(len(summary) + 3):]))


if __name__ == "__main__":
    main()
