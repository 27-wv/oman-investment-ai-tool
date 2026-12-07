import asyncio, sys, re
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

async def input_value(pg, label_start):
    loc = pg.locator('[data-testid="stNumberInput"]').filter(has=pg.locator(f'label:has-text("{label_start}")')).locator("input")
    for i in range(await loc.count()):
        if await loc.nth(i).is_visible():
            return await loc.nth(i).input_value()

async def main():
    out = []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await open_home(b)
        await pg.get_by_role("button", name="Open Case 1").click()
        await wait_idle(pg, 1500)
        # edits in three sections, no Enter
        await tab(pg, "Production & timing"); await set_number(pg, "Operating life", 6)
        await tab(pg, "Taxes & customs"); await set_number(pg, "Corporate income tax rate", 35)
        await tab(pg, "Financing & discount rate"); await set_number(pg, "Discount rate (hurdle", 10)
        await pg.wait_for_timeout(300)
        # look at results before running
        await pg.get_by_text("2 · Results", exact=True).click(); await wait_idle(pg)
        t = await text(pg)
        out.append(("results before run shows 'No results yet'", "No results yet" in t))
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await tab(pg, "Production & timing"); v1 = await input_value(pg, "Operating life")
        await tab(pg, "Taxes & customs"); v2 = await input_value(pg, "Corporate income tax rate")
        await tab(pg, "Financing & discount rate"); v3 = await input_value(pg, "Discount rate (hurdle")
        print("values", v1, v2, v3)
        out.append(("edits kept after switching views (6, 35.00, 10.00)", (v1, v2, v3) == ("6", "35.00", "10.00")))
        # table cell last, editor still open, then Run immediately
        await tab(pg, "Revenue")
        g = await grids(pg)
        await edit_cell(pg, g[0], 0, 1, "1.05")
        await click_run(pg)
        t = await text(pg)
        await pg.screenshot(path="/tmp/chk/pw/case1_results.png", full_page=False)
        out.append(("run 1 done", "Results of Run 1" in t))
        open("/tmp/chk/pw/run1.txt","w").write(t)
        m = re.search(r"NPV \(USD million\)\s*\n\s*([-\d.,]+)", t)
        out.append(("NPV = 18.290 (engine offline 18,290,046)", m and m.group(1) == "18.290"))
        for s in ("Corporate income tax rate", "Operating life", "Discount rate", "price"):
            out.append((f"changes list has {s}", s in t))
        out.append(("description says 35 % used with reference", "Income tax used = 35 %" in t and "reference value 25 %" in t))
        # second round: edit, do not run -> results unchanged + banner
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await tab(pg, "Financing & discount rate"); await set_number(pg, "Discount rate (hurdle", 8, enter=True)
        await wait_idle(pg)
        t = await text(pg)
        open("/tmp/chk/pw/edit2.txt","w").write(t)
        out.append(("inputs view shows 'Inputs changed' banner", "Inputs changed. Click Run Assessment to update results." in t))
        await pg.get_by_text("2 · Results", exact=True).click(); await wait_idle(pg)
        t = await text(pg)
        m = re.search(r"NPV \(USD million\)\s*\n\s*([-\d.,]+)", t)
        out.append(("results unchanged before click (18.290) + banner", m and m.group(1) == "18.290" and "Inputs changed" in t))
        await pg.get_by_text("1 · Project inputs", exact=True).click(); await wait_idle(pg, 800)
        await click_run(pg)
        t = await text(pg)
        m = re.search(r"NPV \(USD million\)\s*\n\s*([-\d.,]+)", t)
        out.append(("run 2 NPV at 8 % = 23.852", "Results of Run 2" in t and m and m.group(1) == "23.852"))
        await b.close()
    for k, v in out:
        print("PASS" if v else "FAIL", k)
asyncio.run(main())
