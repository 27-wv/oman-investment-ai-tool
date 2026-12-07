"""Builds the case-study JSON files. Every value carries a status and source.

Run:  python cases/build_cases.py
"""
import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def blank(name, currency, unit):
    return {
        "meta": {"name": name, "industry": "", "product": "", "location": "custom",
                 "currency": currency, "product_unit": unit},
        "technical": {"capacity_basis": "annual", "nameplate_capacity": None, "utilization": 1.0,
                      "ramp_up": [], "yield": 1.0, "losses": 0.0, "sell_through": 1.0},
        "timing": {"construction_years": 1, "capex_phasing": [1.0], "start_year": 2027, "operating_years": 10},
        "products": [], "capex": [], "variable_costs": [], "fixed_costs": [],
        "land": {"mode": "lease", "area_m2": 0, "lease_rate": 0},
        "working_capital": {"method": "abs", "value": 0, "recovery_share": 1.0},
        "startup": {"amount": 0, "tax_treatment": "expense"},
        "end_of_life": {"salvage_share": {}, "decommissioning_cost": 0},
        "overhaul": {"amount": 0, "interval_years": 0},
        "other_income": 0,
        "escalation": {"product_price": 0, "raw_materials": 0, "utilities": 0, "labour": 0,
                       "other_opex": 0, "capex": 0},
        "tax": {"cit_rate": 0.15, "loss_mode": "carryforward", "loss_carryforward_years": 5,
                "holiday_years": 0, "holiday_eligibility_documented": False, "holiday_losses_indefinite": True,
                "pillar2_in_scope": False, "payment_lag_years": 0, "vat_rate": 0.05,
                "vat_nonrecoverable_share": 0.0, "vat_zero_rated_inputs": False,
                "customs_rate": 0.05, "customs_exempt_capex": False, "customs_exempt_inputs": False},
        "depreciation": {"classes": {}},
        "financing": {"debt_share": 0, "interest_rate": 0, "tenor_years": 0, "grace_years": 0,
                      "repayment": "annuity", "upfront_fee": 0, "cost_of_equity": None},
        "discount": {"rate": 0.10, "basis": ""},
        "provenance": {},
        "case_notes": {},
    }


def prov(p, path, status, source, note=""):
    p["provenance"][path] = {"status": status, "source": source, "note": note}


# ---------------------------------------------------------------------------
# Case 1: Ajax Semiconductor IC production line (Sullivan et al. 2019, Ex. 7-18)
# ---------------------------------------------------------------------------
c1 = blank("Case 1 - IC production line (Sullivan Ex. 7-18, textbook basis)", "USD", "USD of gross income")
c1["meta"].update(industry="Semiconductor / electronics manufacturing", product="Integrated circuits (lumped)")
c1["technical"]["nameplate_capacity"] = 30_000_000
c1["timing"].update(operating_years=5, start_year=None)
c1["products"] = [{"label": "Integrated circuits (gross income, lumped)", "is_main": True, "price": 1.0,
                   "status": "from_files", "source": "SULLIVAN2019"}]
c1["capex"] = [{"id": "facility", "label": "IC production facility", "group": "Equipment", "basis": "abs",
                "value": 60_000_000, "dep_class": "macrs5", "vatable": False, "imported_share": 0,
                "status": "from_files", "source": "SULLIVAN2019"}]
c1["depreciation"]["classes"] = {"macrs5": {"label": "MACRS (GDS) 5-year", "method": "macrs", "macrs_class": 5}}
c1["land"] = {"mode": "purchase", "purchase_cost": 275_000, "recovery_share": 1.0,
              "status": "from_files", "source": "SULLIVAN2019"}
c1["working_capital"] = {"method": "abs", "value": 10_000_000, "recovery_share": 1.0}
c1["fixed_costs"] = [{"label": "Operating expenses (not split in source)", "category": "Operating expenses",
                      "basis": "abs", "value": 8_000_000, "status": "from_files", "source": "SULLIVAN2019"}]
c1["tax"].update(cit_rate=0.25, loss_mode="immediate", vat_rate=0, customs_rate=0)
c1["discount"] = {"rate": 0.12, "basis": "After-tax MARR given in Sullivan et al. (2019) Example 7-18"}
for path in ("technical.nameplate_capacity", "timing.operating_years", "working_capital.value",
             "tax.cit_rate", "discount.rate"):
    prov(c1, path, "from_files", "SULLIVAN2019")
prov(c1, "tax.loss_mode", "from_files", "SULLIVAN2019", "Textbook assumes negative taxable income creates a tax credit (Sec. 7.9)")
c1["case_notes"] = {
    "description": "Ajax Semiconductor evaluates an additional integrated-circuit production line: land USD 275,000, facility USD 60 M (MACRS GDS 5-yr, zero MV after 5 years), working capital USD 10 M, gross income USD 30 M/yr, operating expenses USD 8 M/yr, effective tax rate 25 %, after-tax MARR 12 %.",
    "source": "Sullivan, Wicks & Koelling (2019), Example 7-18 and Table 7-8, pp. 392-393 (student's course file).",
    "modelling_choices": [
        "Revenue is modelled as 30,000,000 'USD of gross income' units at USD 1/unit because the source gives no physical volume; unit costs and break-even are therefore per USD of sales.",
        "The USD 8 M operating expenses are not split into fixed and variable in the source; they are entered as fixed (user assumption) - this only affects break-even, not NPV/IRR.",
    ],
    "source_discrepancies": [
        "Table 7-8 column D header reads '-0.4(C)' but the stated tax rate is 25 %; the tabulated taxes use 25 %.",
        "Table 7-8 shows year-4 tax as -3,772,200; 0.25 x 15,088,000 = -3,772,000 (the ATCF 18,228,000 is consistent with 3,772,000).",
        "Disposal tax credit shown as 1,728,800 in the table and 1,728,000 in the text; 0.25 x 6,912,000 = 1,728,000. Book value printed once as 6,912,900 (should be 6,912,000).",
    ],
    "published_results": {"NPV (project, after tax)": 6158093, "IRR (project, after tax)": 0.153,
                          "ATCF": [-70275000, 19500000, 21300000, 19380000, 18228000, 29367000]},
}

# Oman variant of case 1
c1o = copy.deepcopy(c1)
c1o["meta"]["name"] = "Case 1 - IC production line, Sohar Industrial City (Oman tax basis)"
c1o["meta"]["location"] = "sohar_ic"
c1o["capex"][0]["dep_class"] = "equipment"
c1o["capex"][0]["status"] = "from_files"
c1o["tax"].update(cit_rate=0.15, loss_mode="carryforward", loss_carryforward_years=5,
                  vat_rate=0.05, vat_nonrecoverable_share=0.0, customs_rate=0.05)
c1o["capex"][0]["imported_share"] = 1.0
c1o["land"] = {"mode": "lease", "area_m2": 8094, "lease_rate": 1.0 * 2.6008,
               "status": "verified", "source": "OPAZ_MADAYN"}
c1o["end_of_life"]["salvage_share"] = {"equipment": 0.0}
prov(c1o, "tax.cit_rate", "verified", "PWC_OMAN_RATES")
prov(c1o, "tax.loss_mode", "verified", "PWC_OMAN_DEDUCTIONS", "Stand-alone company: losses carried forward 5 years")
prov(c1o, "tax.customs_rate", "verified", "PWC_OMAN_OTHER")
prov(c1o, "tax.vat_rate", "verified", "PWC_OMAN_OTHER")
prov(c1o, "land.area_m2", "derived", "SULLIVAN2019", "'two or more acres' = 2 acres = 8,094 m2 (minimum stated area)")
prov(c1o, "discount.rate", "from_files", "SULLIVAN2019", "Textbook MARR kept so that only the location/tax effects change")
c1o["case_notes"] = {
    "description": "Same project inputs as the textbook case, re-evaluated under Omani rules at Sohar Industrial City: CIT 15 %, tax depreciation pool 3 (15 % declining balance on NBV), 5-year loss carry-forward, 5 % customs on the imported facility (no exemption assumed), recoverable VAT, Madayn land lease (2 acres at OMR 1/m2/yr) instead of land purchase. The Madayn 5-year industrial exemption is available but is applied only when eligibility is documented (switch in the app).",
    "source": "Project data: Sullivan et al. (2019) Ex. 7-18. Oman parameters: see sources.json.",
    "modelling_choices": ["Whole facility placed in Oman depreciation pool 3 (other machinery, 15 %) because the textbook does not split buildings and equipment (user assumption).",
                          "Facility assumed 100 % imported for customs purposes (user assumption)."],
}

# ---------------------------------------------------------------------------
# Case 2: CO2-to-formic acid plant (Tzitzili et al. 2025, Case A)
# ---------------------------------------------------------------------------
FCI, TCI, OPEX, Q = 21.34e6, 26.74e6, 15.39e6, 13_030.0    # USD, USD, USD/yr, t/yr
c2 = blank("Case 2 - Paper-basis case (CO2-to-formic acid, Tzitzili et al. 2025)", "USD", "t")
c2["meta"].update(industry="Chemicals", product="Formic acid (99.78 wt %)")
c2["technical"]["nameplate_capacity"] = Q
c2["timing"].update(construction_years=1, operating_years=15, start_year=None)
c2["products"] = [{"label": "Formic acid", "is_main": True, "price": round((3.79 + 99.53) / 73.00 * 1000, 1),
                   "status": "derived", "source": "TZITZILI2025",
                   "note": "Base price implied by the paper's regression NPV = 73.00x - 99.53 at NPV = 3.79"}]
c2["capex"] = [{"id": "fci", "label": "Fixed capital investment (lumped, from paper)", "group": "Equipment",
                "basis": "abs", "value": FCI, "dep_class": "sp_sl10", "vatable": False, "imported_share": 0,
                "status": "verified", "source": "TZITZILI2025"}]
c2["depreciation"]["classes"] = {"sp_sl10": {"label": "Straight line, 10 yr, 5 % salvage (SuperPro default; paper value not stated)",
                                             "method": "sl", "life": 10, "sl_salvage_share": 0.05}}
c2["end_of_life"]["salvage_share"] = {"sp_sl10": 0.05}
c2["working_capital"] = {"method": "abs", "value": TCI - FCI, "recovery_share": 1.0}
c2["variable_costs"] = [
    {"label": "Raw materials (CO2, H2, amine, catalyst) - 36 % of OPEX", "category": "Raw materials",
     "specific_consumption": 1.0, "consumption_unit": "t product", "unit_price": round(0.36 * OPEX / Q, 2),
     "basis": "gross", "esc": "raw_materials", "vatable": False, "status": "derived", "source": "TZITZILI2025"},
    {"label": "Utilities (power, steam, chilled & cooling water) - 25 % of OPEX", "category": "Utilities (lumped)",
     "specific_consumption": 1.0, "consumption_unit": "t product", "unit_price": round(0.25 * OPEX / Q, 2),
     "basis": "gross", "esc": "utilities", "vatable": False, "status": "derived", "source": "TZITZILI2025"},
]
c2["fixed_costs"] = [
    {"label": "Labour - 15 % of OPEX", "category": "Labour", "basis": "abs", "value": round(0.15 * OPEX),
     "esc": "labour", "status": "derived", "source": "TZITZILI2025"},
    {"label": "Facility-dependent costs (22 % of OPEX, cash)",
     "category": "Maintenance, insurance & facility", "basis": "abs", "value": round(0.22 * OPEX),
     "esc": "other_opex", "status": "derived", "source": "TZITZILI2025",
     "note": "Paper: unit production cost 'refers exclusively to the ongoing manufacturing expenses', so the published OPEX is treated as cash cost; depreciation is calculated separately by the engine"},
    {"label": "Unallocated remainder (2 % of OPEX)", "category": "Other fixed", "basis": "abs",
     "value": round(0.02 * OPEX), "esc": "other_opex", "status": "derived", "source": "TZITZILI2025",
     "note": "Paper's shares sum to 98 %"},
]
c2["escalation"] = {"product_price": 0.04, "raw_materials": 0.04, "utilities": 0.04, "labour": 0.04,
                    "other_opex": 0.04, "capex": 0.0}
c2["tax"].update(cit_rate=0.40, loss_mode="immediate", vat_rate=0, customs_rate=0)
c2["discount"] = {"rate": 0.10, "basis": "Project assumption: 10 % nominal after-tax base-case hurdle rate (editable). Not an official Oman rate and not the paper's rate (the paper's rate is not stated)."}
c2["rate_scenarios"] = [{"name": "Paper reproduction (7 %)", "rate": 0.07,
                         "note": "7 % = SuperPro Designer documented default NPV rate (INTELLIGEN_SPD); used only to compare with the published NPV of USD 3.79 M"}]
prov(c2, "technical.nameplate_capacity", "verified", "TZITZILI2025")
prov(c2, "timing.operating_years", "verified", "TZITZILI2025")
prov(c2, "timing.construction_years", "user", None, "Construction duration not stated in the paper text")
prov(c2, "working_capital.value", "derived", "TZITZILI2025", "TCI 26.74 M - FCI 21.34 M; split between working capital and start-up not given, all treated as working capital")
prov(c2, "escalation.product_price", "verified", "TZITZILI2025", "4 %/yr inflation stated in paper; applied to prices and costs (assumption about how it was applied)")
prov(c2, "tax.cit_rate", "user", "INTELLIGEN_SPD", "Not stated in paper text; 40 % = SuperPro Designer documented default. Whether the paper kept it is unknown (Table S19 not available)")
prov(c2, "discount.rate", "user", None, "Project assumption (10 % base-case hurdle rate), not an official Oman rate. The paper's own rate is not stated; the 7 % software default is kept as the 'Paper reproduction' scenario")
c2["case_notes"] = {
    "compare_group": "case2",
    "run_label": "Paper-basis case",
    "conclusion": "At the assumed 10 % hurdle rate the paper-basis case does not meet the NPV acceptance criterion (IRR 8.71 %). In the 7 % paper-reproduction scenario it does (NPV USD 3.34 M, published 3.79 M). The result depends on the hurdle rate.",
    "description": "Medium-scale plant converting 14.1 kt/yr CO2 to 13.03 kt/yr formic acid (homogeneous catalytic route, Case A of Tzitzili et al. 2025). The paper reports totals and cost shares only; equipment-level data, prices, tax and discount rates are in supplementary tables that were not available.",
    "source": "Tzitzili et al. (2025), Processes 13(11) 3626, open access (accessed 6 Dec 2026).",
    "modelling_choices": [
        "OPEX split from published shares: raw materials 36 % and utilities 25 % treated as variable; labour 15 %, facility-dependent 22 % and an unallocated 2 % treated as fixed.",
        "Published OPEX (USD 15.39 M/yr) treated as cash cost, because the paper states the unit production cost covers only ongoing manufacturing expenses; depreciation (10-yr SL, 5 % salvage, SuperPro defaults) is added by the engine. An earlier version of this case assumed depreciation was inside the facility-dependent cost; that assumption was not supported by the sources and was removed (see validation/case2_reconciliation.md).",
        "Base selling price USD 1,415.3/t derived from the paper's NPV-price regression.",
        "Tax 40 %: SuperPro Designer documented default (the paper does not state its rate). Base-case discount rate 10 % (project assumption); the 7 % software default is evaluated as the 'Paper reproduction' scenario. 1-year construction is a user assumption (software default is 30 months; see case2_reconciliation.md).",
    ],
    "source_discrepancies": [
        "Paper gives fixed capital USD 21.34 M and total capital USD 26.74 M for Case A; interpreted as FCI vs TCI (difference = working capital + start-up), not as a conflict.",
        "For Case B the paper gives 49.96 M vs 49.99 M - unclear; not used.",
        "Paper says Case B break-even price is '15 % higher' than Case A; 1.61/1.36 = 18 %.",
        "OPEX shares for Case A sum to 98 %.",
    ],
    "published_results": {"Unit production cost (USD/kg)": 1.18, "NPV (USD M)": 3.79, "IRR": 0.0916,
                          "Break-even price (USD/kg)": 1.36, "ROI": 0.1675, "Payback (yr)": 5.97,
                          "NPV slope vs price (USD M per USD/kg)": 73.00},
}

c2o = copy.deepcopy(c2)
c2o.pop("rate_scenarios", None)
c2o["meta"]["name"] = "Case 2 - Duqm case (CO2-to-formic acid, Duqm SEZ, Oman tax basis)"
c2o["meta"]["location"] = "duqm_sez"
c2o["capex"][0]["dep_class"] = "equipment"
c2o["capex"][0]["imported_share"] = 0.6
c2o["capex"][0]["vatable"] = True
c2o["end_of_life"]["salvage_share"] = {"equipment": 0.05}
c2o["escalation"] = {"product_price": 0.01, "raw_materials": 0.01, "utilities": 0.01, "labour": 0.01,
                     "other_opex": 0.01, "capex": 0.0}
c2o["timing"].update(construction_years=2, capex_phasing=[0.4, 0.6], start_year=2027)
c2o["tax"].update(cit_rate=0.15, loss_mode="carryforward", loss_carryforward_years=5, vat_rate=0.05,
                  vat_nonrecoverable_share=0.0, customs_rate=0.05, holiday_years=10,
                  holiday_eligibility_documented=False)
c2o["land"] = {"mode": "lease", "area_m2": 40000, "lease_rate": 0.5 * 2.6008,
               "status": "verified", "source": "SEZAD_COSTS"}
c2o["discount"] = {"rate": 0.10, "basis": "Project assumption: 10 % nominal after-tax base-case hurdle rate (editable), not an official Oman rate. Reference only: average Omani bank lending rate 5.3 % (CBO, Aug 2026) plus a risk premium for a first-of-a-kind chemical plant."}
prov(c2o, "tax.cit_rate", "verified", "PWC_OMAN_RATES")
prov(c2o, "tax.holiday_years", "verified", "EY_SEZFZ2025", "Applies only to qualifying enterprises; not applied until eligibility is documented")
prov(c2o, "land.area_m2", "user", None, "Plot size not in paper - user assumption")
prov(c2o, "escalation.product_price", "user", "NCSI_CPI2025", "1 %/yr, based on 2025 Oman CPI average; forward-looking assumption")
prov(c2o, "discount.rate", "user", "CBO_LENDING2026", "Project assumption (10 % base-case hurdle rate), not an official Oman rate")
prov(c2o, "timing.construction_years", "user", None)
c2o["case_notes"] = {
    "compare_group": "case2",
    "run_label": "Duqm case",
    "conclusion": 'At the assumed 10% hurdle rate, the Duqm case does not meet the NPV acceptance criterion. Its result is sensitive to the hurdle rate and improves with incentives; therefore, this is a conditional preliminary assessment, not a definitive statement that the project is not viable.',
    "description": "Paper-basis plant relocated to the Duqm SEZ (heavy-industry land at OMR 0.500/m2/yr), Omani CIT 15 % with 5-year loss carry-forward, pool-3 tax depreciation, 2-year construction, 1 %/yr escalation and a 10 % MARR. The SEZ 10-year exemption and customs/VAT relief are evaluated only when eligibility is marked as documented.",
    "source": "Plant data: Tzitzili et al. (2025). Oman data: sources.json.",
    "modelling_choices": ["60 % of fixed capital assumed imported (user assumption).",
                          "Utility costs cannot be re-priced at Omani tariffs because the paper gives no kWh/steam quantities; a location comparison therefore only changes land, tax, customs and VAT for this case."],
}

c2i = copy.deepcopy(c2o)
c2i["meta"]["name"] = "Case 2 - Duqm with incentives (eligibility assumed documented)"
c2i["tax"].update(holiday_eligibility_documented=True, customs_exempt_capex=True, customs_exempt_inputs=True,
                  vat_zero_rated_inputs=True)
prov(c2i, "tax.holiday_eligibility_documented", "user", "EY_SEZFZ2025",
     "ASSUMPTION: eligibility for the SEZ 10-year exemption and customs/VAT relief is treated as documented. It is not verified for this project.")
c2i["case_notes"] = copy.deepcopy(c2o["case_notes"])
c2i["case_notes"]["run_label"] = "Duqm with incentives"
c2i["case_notes"]["description"] = ("Same as the Duqm case, but the SEZ incentives are applied as if eligibility were documented: 10-year income-tax "
                                    "exemption (losses in the exemption period carried forward without expiry), customs exemption on capital goods "
                                    "and inputs, and zero-rated VAT on inputs. Eligibility has NOT been verified for this project.")

# ---------------------------------------------------------------------------
# Custom Oman project (all user-defined, illustrative)
# ---------------------------------------------------------------------------
c3 = blank("Custom Oman project - HDPE pipe extrusion plant, Sohar Industrial City (user-defined)", "OMR", "t")
c3["meta"].update(industry="Plastics products", product="HDPE pressure pipe", location="sohar_ic")
c3["technical"].update(nameplate_capacity=12_000, utilization=0.85, ramp_up=[0.6, 0.85], yield_=None)
c3["technical"].pop("yield_", None)
c3["technical"].update({"yield": 0.97, "losses": 0.01})
c3["timing"].update(construction_years=2, capex_phasing=[0.4, 0.6], start_year=2027, operating_years=15)
U = {"status": "user", "source": None}
c3["products"] = [{"label": "HDPE pipe", "is_main": True, "price": 720.0, **U},
                  {"label": "Regrind / scrap sales", "is_main": False, "ratio_to_main": 0.02, "price": 150.0, **U}]
c3["capex"] = [
    {"id": "lines", "label": "Extrusion lines (3)", "group": "Equipment", "basis": "abs", "value": 2_400_000, "dep_class": "equipment", "imported_share": 1.0, "vatable": True, **U},
    {"id": "aux", "label": "Auxiliary systems (chillers, compressors, silos)", "group": "Equipment", "basis": "abs", "value": 400_000, "dep_class": "equipment", "imported_share": 0.8, "vatable": True, **U},
    {"id": "inst", "label": "Installation & piping", "group": "Installation", "basis": "pct_equipment", "value": 0.25, "dep_class": "equipment", "imported_share": 0, "vatable": True, **U},
    {"id": "ei", "label": "Electrical & instrumentation", "group": "Installation", "basis": "pct_equipment", "value": 0.12, "dep_class": "equipment", "imported_share": 0.5, "vatable": True, **U},
    {"id": "bldg", "label": "Production & warehouse buildings", "group": "Buildings & construction", "basis": "abs", "value": 1_000_000, "dep_class": "industrial_buildings", "imported_share": 0, "vatable": True, **U},
    {"id": "site", "label": "Site preparation & utility connections", "group": "Site & infrastructure", "basis": "abs", "value": 300_000, "dep_class": "infrastructure", "imported_share": 0, "vatable": True, **U},
    {"id": "eng", "label": "Engineering & project management", "group": "Engineering & owner's costs", "basis": "pct_equipment", "value": 0.08, "dep_class": "equipment", "imported_share": 0, "vatable": True, **U},
    {"id": "perm", "label": "Permits & approvals", "group": "Engineering & owner's costs", "basis": "abs", "value": 50_000, "dep_class": "equipment", "imported_share": 0, "vatable": False, **U},
    {"id": "cont", "label": "Contingency", "group": "Contingency", "basis": "pct_direct", "value": 0.10, "dep_class": "equipment", "imported_share": 0, "vatable": False, **U},
    {"id": "own", "label": "Owner's costs", "group": "Engineering & owner's costs", "basis": "pct_direct", "value": 0.03, "dep_class": "equipment", "imported_share": 0, "vatable": False, **U},
]
c3["variable_costs"] = [
    {"label": "HDPE resin", "category": "Raw materials", "specific_consumption": 1.02, "consumption_unit": "t", "unit_price": 400.0, "basis": "gross", "esc": "raw_materials", "imported_share": 0, "vatable": True, **U},
    {"label": "Carbon-black masterbatch", "category": "Raw materials", "specific_consumption": 0.025, "consumption_unit": "t", "unit_price": 900.0, "basis": "gross", "esc": "raw_materials", "imported_share": 1.0, "vatable": True, **U},
    {"label": "Electricity", "category": "Electricity", "specific_consumption": 600, "consumption_unit": "kWh", "unit_price": 0.025, "basis": "gross", "esc": "utilities", "vatable": True, "status": "verified", "source": "APSR_TARIFF2025"},
    {"label": "Water", "category": "Water", "specific_consumption": 2.0, "consumption_unit": "m3", "unit_price": 0.990, "basis": "gross", "esc": "utilities", "vatable": True, "status": "verified", "source": "WATER_TARIFF2020"},
    {"label": "Packaging", "category": "Packaging", "specific_consumption": 1.0, "consumption_unit": "t sold", "unit_price": 8.0, "basis": "sales", "esc": "other_opex", "vatable": True, **U},
    {"label": "Outbound logistics", "category": "Logistics", "specific_consumption": 1.0, "consumption_unit": "t sold", "unit_price": 12.0, "basis": "sales", "esc": "other_opex", "vatable": True, **U},
    {"label": "Waste disposal", "category": "Waste", "specific_consumption": 0.01, "consumption_unit": "t", "unit_price": 25.0, "basis": "gross", "esc": "other_opex", "vatable": True, **U},
]
c3["fixed_costs"] = [
    {"label": "Staff (60 FTE)", "category": "Labour", "basis": "headcount", "headcount": 60, "salary": 7200, "benefits_share": 0.15, "esc": "labour", **U},
    {"label": "Training", "category": "Labour", "basis": "abs", "value": 20_000, "esc": "labour", **U},
    {"label": "Maintenance & spares", "category": "Maintenance", "basis": "pct_fci", "value": 0.03, "esc": "other_opex", **U},
    {"label": "Insurance", "category": "Insurance", "basis": "pct_fci", "value": 0.01, "esc": "other_opex", **U},
    {"label": "Administration & overhead", "category": "Administration", "basis": "abs", "value": 150_000, "esc": "other_opex", "vatable": True, **U},
    {"label": "Permits, licences & other fixed", "category": "Other fixed", "basis": "abs", "value": 25_000, "esc": "other_opex", **U},
]
c3["land"] = {"mode": "lease", "area_m2": 25_000, "lease_rate": 1.0, "status": "verified", "source": "OPAZ_MADAYN"}
c3["working_capital"] = {"method": "months_opex", "value": 2, "recovery_share": 1.0}
c3["startup"] = {"amount": 150_000, "tax_treatment": "expense"}
c3["end_of_life"] = {"salvage_share": {"equipment": 0.05}, "decommissioning_cost": 100_000}
c3["overhaul"] = {"amount": 250_000, "interval_years": 5}
c3["escalation"] = {"product_price": 0.01, "raw_materials": 0.01, "utilities": 0.02, "labour": 0.02, "other_opex": 0.01, "capex": 0.02}
c3["tax"].update(holiday_years=5, holiday_eligibility_documented=False)
c3["financing"] = {"debt_share": 0.6, "interest_rate": 0.065, "tenor_years": 7, "grace_years": 1,
                   "repayment": "annuity", "upfront_fee": 0.01, "cost_of_equity": 0.14}
c3["discount"] = {"rate": 0.10, "basis": "User assumption: nominal after-tax WACC for a mid-size Omani manufacturer"}
for path in ("technical.nameplate_capacity", "technical.utilization", "technical.ramp_up", "technical.yield",
             "technical.losses", "timing.operating_years", "timing.construction_years", "financing.debt_share",
             "financing.interest_rate", "discount.rate", "escalation.product_price", "land.area_m2"):
    prov(c3, path, "user", None, "Illustrative user-defined value - not verified")
prov(c3, "financing.interest_rate", "user", "CBO_LENDING2026", "Above the 5.323 % average bank lending rate (Aug 2026) - project-finance margin assumed")
prov(c3, "tax.cit_rate", "verified", "PWC_OMAN_RATES")
prov(c3, "tax.vat_rate", "verified", "PWC_OMAN_OTHER")
prov(c3, "tax.customs_rate", "verified", "PWC_OMAN_OTHER")
prov(c3, "tax.holiday_years", "verified", "OPAZ_MADAYN", "Available to industrial projects subject to approval; not applied until documented")
c3["case_notes"] = {
    "description": "Demonstration of custom-project mode: a 12 kt/yr HDPE pipe plant at Sohar Industrial City. ALL technical and cost values are illustrative user-defined assumptions, not verified data. Only the electricity tariff, water tariff, land rate, CIT, VAT and customs rate come from cited sources.",
    "source": "User-defined; Oman parameters from sources.json.",
}

for fname, case in (("case1_ic_line_textbook.json", c1), ("case1_ic_line_oman_sohar.json", c1o),
                    ("case2_formic_acid_paper.json", c2), ("case2_formic_acid_oman_duqm.json", c2o),
                    ("case2_formic_acid_oman_duqm_incentives.json", c2i),
                    ("case3_custom_hdpe_pipe_sohar.json", c3)):
    # documented assumptions of each case: taxes on; loan financing only where the case has debt
    case["options"] = {"include_tax": True,
                       "include_financing": bool((case.get("financing") or {}).get("debt_share"))}
    (HERE / fname).write_text(json.dumps(case, indent=2))
    print("wrote", fname)
