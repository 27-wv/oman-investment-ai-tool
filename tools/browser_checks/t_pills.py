"""Project pages: side artwork, information card and rounded section buttons.
Run with the app on APP_URL (default http://localhost:8599)."""
import asyncio, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

TEAL_RGB = "rgb(7, 88, 91)"


async def selected_tab(pg):
    sel = pg.locator('.st-key-intabs [data-testid="stTab"][aria-selected="true"]')
    return (await sel.inner_text()).strip(), await sel.evaluate("e => getComputedStyle(e).backgroundColor")


async def main():
    out = []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await open_home(b)
        await pg.get_by_role("button", name="Open Case 1").click(); await wait_idle(pg, 1500)
        card = await pg.locator(".st-key-infodesk .info-card").inner_text()
        out.append(("Case 1 information card text", "Sullivan's textbook example" in card and "Sohar Industrial City" in card))
        await tab(pg, "Operating costs"); await wait_idle(pg, 800)
        name, bg = await selected_tab(pg)
        out.append(("Operating costs pill selected and filled teal", name.endswith("Operating costs") and bg == TEAL_RGB))
        # edit the fixed-cost table; the pill must stay selected after the rerun
        g = await grids(pg)
        await edit_cell(pg, g[1], 0, 1, "8100000", commit=True); await wait_idle(pg, 1500)
        name, bg = await selected_tab(pg)
        out.append(("pill still selected after editing the table", name.endswith("Operating costs") and bg == TEAL_RGB))
        status = await pg.locator(".save-state").inner_text()
        out.append(("save indicator beside Save project shows unsaved edits", "Unsaved" in status))
        # artwork stays outside the working area
        art = await pg.locator(".deco-l").bounding_box()
        art_r = await pg.locator(".deco-r").bounding_box()
        gb = await g[1].bounding_box()
        out.append(("artwork outside the editable table",
                    art["x"] + art["width"] <= gb["x"] and art_r["x"] >= gb["x"] + gb["width"]))
        # keyboard focus ring on the rounded buttons
        t0 = pg.locator('.st-key-intabs [data-testid="stTab"]').first
        await t0.focus(); await pg.keyboard.press("ArrowRight"); await pg.wait_for_timeout(300)
        ring = await pg.evaluate("() => { const e = document.activeElement; const s = getComputedStyle(e);"
                                 " return [e.getAttribute('role'), s.outlineStyle, s.outlineWidth, s.borderRadius]; }")
        out.append(("visible focus ring follows the rounded shape", ring[0] == "tab" and ring[1] == "solid" and ring[3].startswith("999")))
        # draft edit kept after switching sections
        await tab(pg, "Revenue"); await tab(pg, "Operating costs"); await wait_idle(pg, 800)
        g = await grids(pg)
        cells = await g[1].locator('[role="gridcell"]').all_inner_texts()
        print("fixed-cost cells:", cells[:4])
        out.append(("fixed-cost edit kept after switching sections", any("8100000" in c.replace(",", "") for c in cells)))
        # narrow screen: no side artwork, card under the title
        await pg.set_viewport_size({"width": 600, "height": 1000}); await pg.wait_for_timeout(800)
        out.append(("artwork hidden on narrow screens", not await pg.locator(".deco-l").is_visible()))
        out.append(("information card shown under the title on phones", await pg.locator(".info-mobile").is_visible()))
        for g_, btn, words in (("case2", "Open Case 2", "CO₂ into formic acid"),
                               ("new", "Start new project", "preliminary feasibility assessment")):
            q = await open_home(b)
            await q.get_by_role("button", name=btn).click(); await wait_idle(q, 1500)
            c = await q.locator(".st-key-infodesk .info-card").inner_text()
            bgimg = await q.locator(".deco-l").evaluate("e => getComputedStyle(e).backgroundImage")
            out.append((f"{g_}: own card text and artwork", words in c and f"margin_{g_}_left" in bgimg))
        await b.close()
    bad = 0
    for name, ok in out:
        print("PASS" if ok else "FAIL", name)
        bad += not ok
    sys.exit(1 if bad else 0)

asyncio.run(main())
