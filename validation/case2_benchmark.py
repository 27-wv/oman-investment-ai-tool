"""Case 2: how the engine's paper-basis result depends on assumptions the paper
does not state (no calibration: each variant changes one disclosed assumption)."""
import copy, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tea.engine import run
from tea.model import load_case

base = load_case(HERE.parent / "cases" / "case2_formic_acid_paper.json")
base["discount"]["rate"] = 0.07   # paper-reproduction scenario (the case file's base-case hurdle rate is 10 %)


def m(p):
    r = run(p); k = r.kpi
    q = copy.deepcopy(p); q["products"][0]["price"] += 1000
    slope = (run(q, compute_msp=False).kpi["NPV (project, after tax)"] - k["NPV (project, after tax)"]) / 1e6
    cf = list(r.cf["Project net cash flow"])
    nsc = sum(1 for a, b in zip(cf[:-1], cf[1:]) if a * b < 0)
    irr = k["IRR (project, after tax)"] if nsc <= 1 else None
    return k["NPV (project, after tax)"] / 1e6, irr, k["Minimum selling price (NPV = 0)"] / 1000, slope, k["Unit production cost incl. depreciation"] / 1000


variants = [("Base paper-basis assumptions (4 %/yr escalation of prices and costs, 1-yr construction, 7 %, 40 % tax)", lambda p: None)]
def noesc(p): p["escalation"] = {k: 0 for k in p["escalation"]}
def c3(p): p["timing"].update(construction_years=3, capex_phasing=[0.3, 0.4, 0.3])
def costesc(p): p["escalation"]["product_price"] = 0.0
def tax25(p): p["tax"]["cit_rate"] = 0.25
def r10(p): p["discount"]["rate"] = 0.10
variants += [("No escalation (constant prices)", noesc), ("Costs escalate 4 %/yr, price constant", costesc),
             ("3-yr construction (30/40/30)", c3), ("No escalation + 3-yr construction", lambda p: (noesc(p), c3(p))),
             ("Tax 25 % instead of 40 %", tax25), ("Discount rate 10 % instead of 7 %", r10)]
rows = ["| Variant | NPV (USD M) | IRR | MSP (USD/kg) | dNPV/dprice (USD M per USD/kg) | Unit cost incl. dep. (USD/kg) |", "|---|---|---|---|---|---|",
        "| **Published (Tzitzili et al. 2025, Case A)** | 3.79 | 9.16 % | 1.36 | 73.00 | 1.18 |"]
for name, f in variants:
    p = copy.deepcopy(base); f(p)
    npv, irr, msp, slope, uc = m(p)
    rows.append(f"| {name} | {npv:.2f} | {"n/m (multiple sign changes)" if irr is None else f"{irr*100:.2f} %"} | {msp:.3f} | {slope:.1f} | {uc:.3f} |")
out = "\n".join(["# Case 2 benchmark against the published study", "",
                 "The engine reproduces the paper's unit production cost (USD 1.18/kg) by construction of the inputs. NPV, IRR and MSP depend on "
                 "the discount rate, tax rate, depreciation, construction period and escalation basis, which are in the paper's supplementary "
                 "Table S19 and were not available. The table shows how the result moves with each undisclosed assumption. No variant was "
                 "tuned to match the paper.", ""] + rows)
(HERE / "case2_benchmark.md").write_text(out)
print(out)
