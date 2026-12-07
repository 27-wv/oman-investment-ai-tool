import sys, copy, json; import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from tea.workflow import blank_project, prepare
from tea.engine import run
from tea.model import mark_user_edit
p=blank_project()
p["meta"].update(name="Ammonia test", product="Ammonia")
p["technical"]["nameplate_capacity"]=10000; p["timing"]["operating_years"]=3
p["products"]=[{"label":"Ammonia","is_main":True,"price":300,"status":"user"}]
p["capex"]=[{"label":"Plant","value":3e6,"status":"user"}]
p["variable_costs"]=[{"label":"Electricity","specific_consumption":5000,"consumption_unit":"kWh","unit_price":0.02,"status":"user"}]
p["fixed_costs"]=[{"label":"Fixed costs","value":5e5,"status":"user"}]
p["working_capital"]["value"]=3e5
out={}
def go(tag, q):
    r=run(prepare(q)[0]); k=r.kpi
    out[tag]=dict(npv=k["NPV (project, after tax)"], irr=k["IRR (project, after tax)"], eirr=k["Equity IRR"], enpv=k.get("NPV (equity)"), cf=list(r.cf["Project net cash flow"]))
    print(tag, round(k["NPV (project, after tax)"],2), k["IRR (project, after tax)"], k["Equity IRR"], [round(x) for x in r.cf["Project net cash flow"]])
go("A_off_off", p)
q=copy.deepcopy(p); q["discount"]["rate"]=0.12; go("A12", q)
b=copy.deepcopy(p); b["options"]["include_tax"]=True; mark_user_edit(b,"tax.cit_rate",0.15); b["tax"]["cit_rate"]=0.20; go("B_tax_on_cit20", b)
c=copy.deepcopy(b); c["options"]["include_tax"]=False; c["options"]["include_financing"]=True
c["financing"].update(debt_share=0.5, interest_rate=0.06, tenor_years=3, grace_years=0); go("C_fin_on", c)
d=copy.deepcopy(c); d["options"]["include_tax"]=True; go("D_both_on", d)
json.dump(out, open('/tmp/chk/ammonia_expected.json','w'))
