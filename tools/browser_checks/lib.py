import os
os.makedirs("/tmp/chk/pw", exist_ok=True)
URL_DEFAULT = os.environ.get("APP_URL", "http://localhost:8599")
import asyncio, re
from playwright.async_api import async_playwright
URL = URL_DEFAULT

async def wait_idle(pg, t=400):
    # wait until Streamlit is not running
    await pg.wait_for_timeout(t)
    for _ in range(600):
        running = await pg.locator('[data-testid="stStatusWidget"]').count()
        if not running:
            break
        await pg.wait_for_timeout(250)
    await pg.wait_for_timeout(300)

async def open_home(b):
    pg = await b.new_page(viewport={"width": 1366, "height": 1000})
    await pg.goto(URL)
    await pg.wait_for_selector("text=Oman Industrial Feasibility Tool", timeout=60000)
    await wait_idle(pg)
    return pg

async def tab(pg, name):
    # input tabs carry an icon before the label, so match the label at the end of the name
    await pg.get_by_role("tab", name=re.compile(r"(^|\s)" + re.escape(name) + "$")).first.click()
    await pg.wait_for_timeout(300)

async def set_number(pg, label_start, value, enter=False):
    """Type into the number input whose label starts with label_start (visible tab)."""
    loc = pg.locator('[data-testid="stNumberInput"]').filter(has=pg.locator(f'label:has-text("{label_start}")')).locator("input")
    n = await loc.count()
    vis = [i for i in range(n) if await loc.nth(i).is_visible()]
    el = loc.nth(vis[0])
    await el.click()
    await el.fill(str(value))
    if enter:
        await el.press("Enter")

async def set_text(pg, label_start, value):
    loc = pg.locator('[data-testid="stTextInput"]').filter(has=pg.locator(f'label:has-text("{label_start}")')).locator("input")
    n = await loc.count()
    vis = [i for i in range(n) if await loc.nth(i).is_visible()]
    el = loc.nth(vis[0]); await el.click(); await el.fill(str(value))

async def grids(pg):
    g = pg.locator('[data-testid="stDataFrame"]')
    n = await g.count()
    return [g.nth(i) for i in range(n) if await g.nth(i).is_visible()]

async def edit_cell(pg, grid, row, col, value, commit=False):
    """row 0 = first data row; col = visible column index (0 = first). Click cell, type value."""
    await grid.scroll_into_view_if_needed(); await pg.wait_for_timeout(300)
    box = await grid.bounding_box()
    # header 35 px, rows 35 px; find column x by scanning header cells via arrow keys
    await pg.mouse.click(box["x"] + 60, box["y"] + 35 + 17 + 35 * row)
    await pg.wait_for_timeout(350)
    if await pg.evaluate("['INPUT','TEXTAREA'].includes(document.activeElement.tagName)"):
        await pg.keyboard.press("Escape")
        await pg.wait_for_timeout(250)
    for _ in range(col):
        await pg.keyboard.press("ArrowRight")
        await pg.wait_for_timeout(60)
    await pg.keyboard.press("Enter")          # open the cell editor
    await pg.wait_for_timeout(600)
    await pg.keyboard.press("Control+A")
    await pg.keyboard.type(str(value), delay=40)
    if commit:
        await pg.keyboard.press("Enter")

async def click_run(pg):
    await pg.get_by_role("button", name="Run Assessment").click()
    await wait_idle(pg, 1500)
    try:
        await pg.wait_for_selector('[data-testid="stMetricValue"]', timeout=60000)
    except Exception:
        pass
    await wait_idle(pg, 800)

async def text(pg):
    return await pg.locator("section.main, [data-testid='stMain']").first.inner_text()

DBG = []
async def add_row(pg, grid, row, entries, last_open=False):
    """Click the trailing add-row at `row`, type the first entry, then fill each
    further column by selecting the cell afresh (row, col0) + ArrowRight × col.
    str/number = type value, "TOGGLE" = toggle checkbox, None = skip column."""
    await grid.scroll_into_view_if_needed(); await pg.wait_for_timeout(300)
    box = await grid.bounding_box()
    await pg.mouse.click(box["x"] + 60, box["y"] + 35 + 17 + 35 * row)
    await pg.wait_for_timeout(700)
    await pg.keyboard.type(str(entries[0]), delay=30)
    await pg.keyboard.press("Tab")
    await pg.wait_for_timeout(1500)
    await wait_idle(pg, 500)
    for col, v in enumerate(entries[1:], start=1):
        last = col == len(entries) - 1
        if v is None:
            continue
        box = await grid.bounding_box()
        await pg.mouse.click(box["x"] + 60, box["y"] + 35 + 17 + 35 * row)
        await pg.wait_for_timeout(350)
        # a click on an already selected cell opens its editor: close it, keep the selection
        if await pg.evaluate("['INPUT','TEXTAREA'].includes(document.activeElement.tagName)"):
            await pg.keyboard.press("Escape")
            await pg.wait_for_timeout(250)
        if DBG:
            await pg.screenshot(path=f"/tmp/chk/pw/dbg_{entries[0]}_{col}.png"); print("box", box)
        for _ in range(col):
            await pg.keyboard.press("ArrowRight")
            await pg.wait_for_timeout(60)
        if v == "TOGGLE":
            await pg.keyboard.press("Space")
            await wait_idle(pg, 600)
            continue
        await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(500)
        await pg.keyboard.press("Control+A")
        await pg.keyboard.type(str(v), delay=30)
        if last and last_open:
            break
        await pg.keyboard.press("Tab")
        await pg.wait_for_timeout(1500)
        await wait_idle(pg, 500)
    await pg.wait_for_timeout(300)
