import asyncio, sys, re
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
out = []
def check(n, c, info=""): out.append((n, bool(c), info))
async def cells(pg):
    return await pg.evaluate("""() => Array.from(document.querySelectorAll('[id^="glide-cell"]')).map(e => [e.id, e.textContent])""")
async def val(pg, label_start):
    loc = pg.locator('[data-testid="stNumberInput"]').filter(has=pg.locator(f'label:has-text("{label_start}")')).locator("input")
    for i in range(await loc.count()):
        if await loc.nth(i).is_visible():
            return await loc.nth(i).input_value()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await open_home(b)
        await pg.get_by_role("button", name="Open Case 2").click(); await wait_idle(pg, 1500)
        await pg.get_by_text("Duqm case", exact=True).click(); await wait_idle(pg, 1200)
        t = await text(pg)
        await tab(pg, "Capital & land")
        check("Duqm variant opened (working capital 5,400,000)", await val(pg, "Working capital (USD") == "5400000.00")
        await set_number(pg, "Working capital (USD", 5000000)
        await tab(pg, "Operating costs")
        gs = await grids(pg)
        await edit_cell(pg, gs[0], 0, 3, "450", commit=True)   # raw-material price
        await wait_idle(pg, 1200)
        gs = await grids(pg)
        fixed = gs[1]
        await fixed.scroll_into_view_if_needed(); await pg.wait_for_timeout(300)
        box = await fixed.bounding_box()
        await pg.mouse.click(box["x"] + 16, box["y"] + 35 + 17 + 35 * 2)   # row marker of row 3
        await pg.wait_for_timeout(400)
        await pg.keyboard.press("Delete"); await wait_idle(pg, 1200)
        gs = await grids(pg); fixed = gs[1]
        await add_row(pg, fixed, 2, ["Security", 120000], last_open=True)   # last cell typed, editor still open
        c = await cells(pg)
        check("fixed-cost row deleted", not any("Unallocated" in x[1] for x in c))
        await click_run(pg)
        t = await text(pg)
        m = re.search(r"Net present value \(NPV\)\s+([-\d,]+) USD", t)
        check("NPV = -4,105,514 USD (offline engine)", m and m.group(1) == "-4,105,514", m and m.group(1))
        check("change list: WC, deleted row, added row, price",
              all(s in t for s in ("Working-capital value", "row deleted", "row added", "unit_price")), "")
        check("conclusion labelled as written for the original inputs", "Conclusion written for the original example inputs" in t)
        await pg.screenshot(path="/tmp/chk/pw/case2_results.png")
        # leave with unsaved edits -> dialog
        await pg.get_by_role("button", name="← Home").click(); await wait_idle(pg, 800)
        t = await text(pg) + await pg.locator('[role="dialog"]').inner_text() if await pg.locator('[role="dialog"]').count() else await text(pg)
        check("leaving with unsaved edits offers a save", "Save project file (.json) and go home" in t)
        await pg.get_by_role("button", name="Leave without saving").click(); await wait_idle(pg, 800)
        check("home page shown and notes unsaved edits", "You have unsaved edits in this project" in await text(pg))
        await pg.get_by_role("button", name="Open Case 2").click(); await wait_idle(pg, 1500)
        await tab(pg, "Capital & land")
        check("edited copy kept in the session", await val(pg, "Working capital (USD") == "5000000.00")
        await pg.get_by_role("button", name="Reload original").click(); await pg.wait_for_timeout(500)
        await pg.get_by_role("button", name="Yes, reload the original").click(); await wait_idle(pg, 1200)
        await tab(pg, "Capital & land")
        check("Reload original restores 5,400,000", await val(pg, "Working capital (USD") == "5400000.00")
        await b.close()
    for n, ok, info in out:
        print("PASS" if ok else "FAIL", n, "" if ok else info)
asyncio.run(main())
