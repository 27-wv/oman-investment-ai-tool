import asyncio, sys, re, json, subprocess
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
EXP = json.load(open("/tmp/chk/ammonia_expected.json"))
out = []
def check(name, cond, info=""):
    out.append((name, bool(cond), info))

async def val(pg, label_start):
    loc = pg.locator('[data-testid="stNumberInput"]').filter(has=pg.locator(f'label:has-text("{label_start}")')).locator("input")
    for i in range(await loc.count()):
        if await loc.nth(i).is_visible():
            return await loc.nth(i).input_value()

async def toggle(pg, label):
    t = pg.locator('[data-testid="stCheckbox"]').filter(has_text=label)
    await t.first.click()
    await wait_idle(pg)

async def kpis(pg):
    t = await text(pg)
    npv = re.search(r"Net present value \(NPV\)\s+([-\d,]+) OMR", t)
    irr = re.search(r"Internal rate of return \(IRR\)\s+([-\d.]+ %|Not defined[^\n\t]*)", t)
    eirr = re.search(r"Equity IRR\s+([^\t\n]+)", t)
    return (npv and npv.group(1), irr and irr.group(1), eirr and eirr.group(1), t)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await open_home(b)
        # visit and run Case 2 first so the session holds another project's data
        await pg.get_by_role("button", name="Open Case 2").click(); await wait_idle(pg, 1500)
        await click_run(pg)
        await pg.get_by_role("button", name="← Home").click(); await wait_idle(pg)
        await pg.get_by_role("button", name="Start new project").click(); await wait_idle(pg, 1500)
        # ---- clean start
        await tab(pg, "Production & timing")
        check("capacity empty", await val(pg, "Nameplate capacity") == "")
        check("operating life empty", await val(pg, "Operating life") == "")
        await tab(pg, "Capital & land")
        check("working capital, start-up, decommissioning, land empty",
              [await val(pg, s) for s in ("Working capital (OMR", "Start-up cost", "Decommissioning cost", "Land area")] == ["", "", "", ""])
        await tab(pg, "Taxes & customs")
        t = await text(pg)
        check("tax switch starts OFF with message", "Taxes and customs excluded by user assumption." in t)
        await tab(pg, "Financing & discount rate")
        t = await text(pg)
        check("financing switch starts OFF, discount rate visible = 10.00 labelled Default",
              "Loan financing switched off" in t and await val(pg, "Discount rate (hurdle") == "10.00" and "Default" in t)
        await click_run(pg)
        t = await text(pg)
        check("validation names fields and sections, tables empty",
              all(s in t for s in ("Nameplate capacity", "Operating life", "Products table", "CAPEX table", "Production & timing", "Revenue", "Capital & land")))
        # ---- enter the ammonia test case
        await tab(pg, "Project & location")
        await set_text(pg, "Project name", "Ammonia test"); await set_text(pg, "Main product", "Ammonia")
        await tab(pg, "Production & timing")
        await set_number(pg, "Nameplate capacity", 10000); await set_number(pg, "Operating life", 3)
        await tab(pg, "Revenue"); g = (await grids(pg))[0]
        await add_row(pg, g, 0, ["Ammonia", 300, "TOGGLE"]); await wait_idle(pg)
        await tab(pg, "Capital & land"); g = (await grids(pg))[0]
        await add_row(pg, g, 0, ["Plant", 3000000]); await wait_idle(pg)
        print("CAPEX cells", await pg.evaluate("""() => Array.from(document.querySelectorAll('[id^="glide-cell"]')).map(e => [e.id, e.textContent])"""))
        await pg.screenshot(path="/tmp/chk/pw/capex_after.png")
        await set_number(pg, "Working capital (OMR", 300000)
        await tab(pg, "Operating costs"); gs = await grids(pg)
        await add_row(pg, gs[0], 0, ["Electricity", 5000, "kWh", 0.02]); await wait_idle(pg)
        gs = await grids(pg)
        await add_row(pg, gs[1], 0, ["Fixed costs", 500000], last_open=True)   # last cell still open
        await click_run(pg)
        npv, irr, eirr, t = await kpis(pg)
        await pg.screenshot(path="/tmp/chk/pw/amm_results.png")
        check("A both OFF: NPV 655,672 / IRR 20.62 %", npv == "655,672" and irr == "20.62 %", f"{npv} {irr}")
        check("A: taxes excluded message in run description", "Taxes and customs excluded by user assumption" in t)
        # Excel + PDF of this run
        await tab(pg, "Report & downloads")
        await pg.get_by_role("button", name="Build Excel workbook").click(); await wait_idle(pg, 1500)
        async with pg.expect_download() as d:
            await pg.get_by_role("button", name=re.compile("Download Excel")).click()
        await (await d.value).save_as("/tmp/chk/pw/ammonia.xlsx")
        await pg.get_by_role("button", name="Build PDF report").click()
        await pg.wait_for_selector("text=Download PDF", timeout=240000)
        async with pg.expect_download() as d:
            await pg.get_by_role("button", name=re.compile("Download PDF")).click()
        await (await d.value).save_as("/tmp/chk/pw/ammonia.pdf")
        # ---- 12 %
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await tab(pg, "Financing & discount rate"); await set_number(pg, "Discount rate (hurdle", 12)
        await click_run(pg); npv, irr, eirr, t = await kpis(pg)
        check("A at 12 %: NPV 516,281 / IRR 20.62 %", npv == "516,281" and irr == "20.62 %", f"{npv} {irr}")
        # ---- B: tax ON, CIT 20
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await tab(pg, "Financing & discount rate"); await set_number(pg, "Discount rate (hurdle", 10, enter=True); await wait_idle(pg)
        await tab(pg, "Taxes & customs"); await toggle(pg, "Include taxes and customs")
        check("B: tax fields show Oman reference 15 %", await val(pg, "Corporate income tax rate") == "15.00")
        await set_number(pg, "Corporate income tax rate", 20)
        await click_run(pg); npv, irr, eirr, t = await kpis(pg)
        check(f"B tax ON: NPV {EXP['B_tax_on_cit20']['npv']:,.0f}", npv == f"{EXP['B_tax_on_cit20']['npv']:,.0f}", f"{npv} {irr}")
        check("B: description states 20 % used and reference 15 %", "Income tax used = 20 %" in t and "reference value 15 %" in t)
        # ---- C: tax OFF, financing ON
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await tab(pg, "Taxes & customs"); await toggle(pg, "Include taxes and customs")
        await tab(pg, "Financing & discount rate"); await toggle(pg, "Include loan financing")
        await set_number(pg, "Debt share", 50); await set_number(pg, "Loan interest rate", 6)
        await set_number(pg, "Repayment period", 3); await set_number(pg, "Grace period", 0)
        await click_run(pg); npv, irr, eirr, t = await kpis(pg)
        check("C financing ON, tax OFF: project NPV unchanged 655,672; equity IRR 33.65 %",
              npv == "655,672" and eirr and eirr.startswith("33.65"), f"{npv} {eirr}")
        # ---- D: both ON, CIT 20 kept
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await tab(pg, "Taxes & customs"); await toggle(pg, "Include taxes and customs")
        check("D: CIT draft 20 kept while switch was OFF", await val(pg, "Corporate income tax rate") == "20.00")
        await click_run(pg); npv, irr, eirr, t = await kpis(pg)
        check(f"D both ON: NPV {EXP['D_both_on']['npv']:,.0f}, equity IRR 22.76 %",
              npv == f"{EXP['D_both_on']['npv']:,.0f}" and eirr and eirr.startswith("22.76"), f"{npv} {eirr}")
        # ---- clear all
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await pg.get_by_role("button", name="Clear all").click(); await pg.wait_for_timeout(500)
        await pg.get_by_role("button", name="Yes, clear everything").click(); await wait_idle(pg, 1200)
        await click_run(pg); t = await text(pg)
        check("Clear all empties tables and values", "Products table" in t and "CAPEX table" in t and "Nameplate capacity" in t)
        await b.close()
    # file checks
    import openpyxl
    wb = openpyxl.load_workbook("/tmp/chk/pw/ammonia.xlsx", data_only=True)
    ws = wb["Cash flow"]; hdr = [c.value for c in ws[1]]
    col = hdr.index("Project net cash flow")
    cfs = [r[col] for r in ws.iter_rows(min_row=2, values_only=True)]
    check("Excel cash flows -3.3M, 1.5M, 1.5M, 1.8M", [round(x) for x in cfs] == [-3300000, 1500000, 1500000, 1800000], str(cfs))
    run_sheet = [r[0] for r in wb["Run"].iter_rows(min_row=2, values_only=True)]
    check("Excel names its run", str(run_sheet[0]).startswith("Run 1 of"), run_sheet[0])
    pdf = subprocess.run(["pdftotext", "-layout", "/tmp/chk/pw/ammonia.pdf", "-"], capture_output=True, text=True).stdout
    check("PDF NPV 655,672 OMR and IRR 20.62 %", "655,672 OMR" in pdf and "20.62 %" in pdf)
    bad = [w for w in ("HDPE", "Formic", "formic", "Integrated circuit", "Sullivan", "Tzitzili", "Duqm case") if w in pdf]
    check("PDF contains only ammonia data", "Ammonia" in pdf and not bad, f"other-project words: {bad}")
    check("PDF says which run", "Run 1 of" in pdf)
    for n, ok, info in out:
        print("PASS" if ok else "FAIL", n, "" if ok else info)
asyncio.run(main())
